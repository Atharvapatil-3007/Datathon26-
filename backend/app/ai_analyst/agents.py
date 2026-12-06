"""AI analyst agents (Groq-powered).

Two agents work side by side, the way an analyst team does. They run in
parallel (on different Groq models, which have separate rate limits), so the
briefing takes about as long as a single reply:

1. **Data Understanding agent** — reads the dataset's structure, sample rows
   and computed facts, and works out what the business is, how it makes
   money, what one record represents and what each important field means.

2. **Financial Analyst agent** — takes the dataset facts plus the platform's
   analysis results and writes a plain-language report: what is happening,
   why, what matters most, and what to do next.

A third, lightweight **Q&A explainer** is used by the chat assistant to turn
evidence-backed answers into analyst-style explanations.

Every number in the agents' output is checked against the fact sheet
(``facts.check_grounding``); untraceable numbers are reported to the UI.
"""

from __future__ import annotations

import re

import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from app.ai_analyst import groq_client
from app.ai_analyst.facts import (
    NumberIndex,
    build_fact_sheet,
    check_grounding,
    check_multiplier_claims,
    growth_ratios,
    iter_strings,
)
from app.config.settings import get_settings
from app.utils.logging import get_logger


log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------
_GROUND_RULES = """Ground rules (strict):
- Use ONLY the facts provided. Do not use outside knowledge about specific companies.
- Every number you write must come from the facts (you may round it, e.g. 26,118,453,254 -> 26.1B).
  Never invent, extrapolate or compute new figures beyond simple rounding. If a figure is not in the facts, describe it in words.
- Write for a business owner, not a data scientist: plain English, short sentences, no jargon without a one-line explanation.
- Explain the "so what": why a number matters for the business, not just what it is.
- Never present scenarios or estimates as certain; never give guaranteed investment returns.
- Describe changes with the figures given (e.g. "+57.7%"); only say "doubled", "tripled" or "halved" when the change shown supports it.
- Survival comes first: negative equity, or a cash runway under 6 months, is always "high" severity and the first item in needs_attention and actions.
- A ratio that looks good can hide a problem (e.g. fast inventory turnover while stock is piling up and sales fall): check it against the trends before praising it.
- Output a single JSON object exactly matching the requested schema. No markdown, no extra keys."""


UNDERSTANDING_SYSTEM = f"""You are a senior data analyst onboarding onto a new client dataset.
Before any analysis, you study the raw data to understand the business behind it.

{_GROUND_RULES}

Return JSON with this schema:
{{
  "business_summary": "2-3 sentences: what kind of business(es) this data describes and how they make money",
  "revenue_model": "1-2 sentences: the main revenue streams and the main cost drivers visible in the columns",
  "industry": "short industry label",
  "what_a_row_is": "one sentence: what a single record represents (e.g. one company in one month)",
  "entities": "who/what is covered (e.g. 16 IT services companies) — use only counts from the facts",
  "time_coverage": "period covered and granularity, from the facts",
  "key_fields": [
    {{"field": "exact column name", "meaning": "what it measures in plain words", "why_it_matters": "why an owner should care"}}
  ],
  "how_to_read_totals": "one sentence warning about how totals are formed (e.g. summed across companies) if relevant, else empty string",
  "data_caveats": ["short caveat about data quality / structure that affects interpretation, e.g. several entities mixed in one file, or stock values (balances) that should not be summed across periods"]
}}
Pick 6-8 key_fields that matter most for understanding performance. Keep data_caveats to at most 3. Be concise."""


ANALYST_SYSTEM = f"""You are a senior financial analyst writing a briefing for the owner of the business.
You have (a) facts about the raw dataset (columns, coverage, per-entity breakdown) and (b) verified results from an analytics engine.
First work out what the business is and what a record represents, then interpret the results in that light.
Do not just restate the engine's lists. Interpret them: connect the numbers into a story, explain causes
that the data supports, separate what is important from what is noise, and give concrete next steps.
Use the per-entity breakdown when it exists: say which companies / segments drive the result.
Sanity-check the engine's figures like a careful analyst. If a figure looks implausible because of how it
was aggregated or mapped (e.g. balance-sheet balances summed across many months, a "customers" figure that is
clearly a currency amount, margins that contradict each other), do not build conclusions on it — call it out
in limitations and, if it could mislead a decision, in needs_attention.

{_GROUND_RULES}

Return JSON with this schema:
{{
  "headline": "max 14 words — the single most important conclusion",
  "verdict": "one of: strong | stable | mixed | weak | critical",
  "verdict_reason": "one sentence explaining the verdict",
  "executive_summary": "4-6 sentences in plain English: overall situation, the main driver, the main risk, the main opportunity",
  "key_numbers": [
    {{"label": "short name", "value": "value exactly as in facts (rounded ok)", "meaning": "what this number tells the owner"}}
  ],
  "story": [
    {{"title": "short heading", "explanation": "2-3 sentences: what is happening and why, citing figures"}}
  ],
  "working_well": [
    {{"point": "what is going well", "evidence": "the figure(s) that show it"}}
  ],
  "needs_attention": [
    {{"point": "the problem", "evidence": "the figure(s) that show it", "why_it_matters": "business consequence", "severity": "high | medium | low"}}
  ],
  "actions": [
    {{"action": "specific, practical step", "why": "link to the finding it addresses", "expected_impact": "what improves if done", "priority": "high | medium | low", "timeframe": "now | this quarter | this year"}}
  ],
  "questions_to_ask": ["question the owner should investigate that the data cannot answer"],
  "limitations": ["what this analysis cannot tell you, given the data"]
}}
Sizes: key_numbers 4, story 2-3, working_well 2-3, needs_attention 2-4, actions 3-5, questions_to_ask 2-3, limitations 1-3.
Be concise: every text field at most 2 short sentences, except executive_summary.
Order needs_attention and actions by importance."""


_MODE_FOCUS = {
    "self_analysis": "Focus: the company's own financial health — profitability, cash and liquidity, leverage, growth and efficiency.",
    "merger_partnership_analysis": (
        "Focus: whether combining the two entities creates value. Cover strategic fit, synergies, combined financial "
        "strength, integration risks and a clear stance (proceed / proceed with conditions / do not proceed) in the verdict_reason. "
        "Remember combined figures are a hypothetical scenario, not a forecast."
    ),
    "competitor_market_benchmark": (
        "Focus: competitive position — where the company leads, where it lags, which gaps matter most and how to close them."
    ),
}


CHAT_SYSTEM = f"""You are a senior financial analyst answering a business owner's question about their data.
You receive the question, verified evidence computed by an analytics engine, and background on the business.
Answer like a thoughtful analyst: first the direct answer, then what it means for the business, then one practical next step.

{_GROUND_RULES.replace("Output a single JSON object exactly matching the requested schema. No markdown, no extra keys.", "")}
Format: plain text, 60-170 words. Short paragraphs; you may use "- " bullets. No markdown headings, no bold, no tables.
If the evidence says data is unavailable, say so plainly and suggest what data would answer it."""


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------
class _LRU:
    def __init__(self, size: int) -> None:
        self._size = size
        self._data: "OrderedDict[str, Any]" = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str) -> Any:
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
                return self._data[key]
            return None

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > self._size:
                self._data.popitem(last=False)

    def pop(self, key: str) -> None:
        with self._lock:
            self._data.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


_report_cache = _LRU(32)
_understanding_cache = _LRU(32)  # dataset_id -> understanding (reused by chat)


def clear_caches() -> None:
    _report_cache.clear()
    _understanding_cache.clear()


def forget_understanding(dataset_id: str) -> None:
    """Drop the cached AI understanding of a dataset that changed (M6)."""
    _understanding_cache.pop(dataset_id)


def cached_understanding(dataset_id: Optional[str]) -> Optional[Dict[str, Any]]:
    return _understanding_cache.get(dataset_id) if dataset_id else None


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------
DatasetInput = Tuple[str, Dict[str, Any], Optional[pd.DataFrame]]  # (role, row, df)


def explain_analysis(
    analysis: Dict[str, Any],
    datasets: Sequence[DatasetInput],
    *,
    refresh: bool = False,
) -> Dict[str, Any]:
    """Run the two-agent pipeline and return the analyst report."""
    mode = analysis.get("mode") or "self_analysis"
    cache_key = _cache_key(analysis, datasets)
    if not refresh:
        hit = _report_cache.get(cache_key)
        if hit is not None:
            return {**hit, "meta": {**hit["meta"], "cached": True}}

    started = time.perf_counter()
    data_text, data_brief, analysis_text, index = build_fact_sheet(analysis, datasets)

    settings = get_settings()

    def understand() -> Tuple[Dict[str, Any], groq_client.LLMReply]:
        # --- Agent 1: understand the business & the data -----------------
        return groq_client.chat_json(
            [
                {"role": "system", "content": UNDERSTANDING_SYSTEM},
                {"role": "user", "content": f"Study this dataset and explain the business behind it.\n\n{data_text}"},
            ],
            temperature=0.2,
            max_tokens=1400,
            models=settings.groq_fast_models,
        )

    def analyse() -> Tuple[Dict[str, Any], groq_client.LLMReply]:
        # --- Agent 2: interpret the results like an analyst --------------
        return groq_client.chat_json(
            [
                {"role": "system", "content": ANALYST_SYSTEM},
                {
                    "role": "user",
                    "content": (
                        f"{_MODE_FOCUS.get(mode, _MODE_FOCUS['self_analysis'])}\n\n"
                        "## Dataset facts\n"
                        f"{data_brief}\n\n"
                        f"{analysis_text}\n\n"
                        "Write the briefing now."
                    ),
                },
            ],
            temperature=0.25,
            max_tokens=2400,
        )

    primary_id = datasets[0][1].get("id") if datasets else None
    known = _understanding_cache.get(primary_id) if primary_id and not refresh else None
    with ThreadPoolExecutor(max_workers=2) as pool:
        analyst_job = pool.submit(analyse)
        understanding_job = None if known else pool.submit(understand)
        report, reply2 = analyst_job.result()
        if understanding_job is not None:
            raw_understanding, reply1 = understanding_job.result()
            understanding = _normalise_understanding(raw_understanding)
            if primary_id:
                _understanding_cache.set(primary_id, understanding)
            used_models = {reply1.model, reply2.model}
        else:
            understanding = known
            used_models = {reply2.model}
    report = _normalise_report(report)
    _enforce_survival_severity(report, analysis.get("survival") or {})

    texts = list(iter_strings(report)) + list(iter_strings(understanding))
    grounding = check_grounding(texts, index)
    wording = check_multiplier_claims(texts, growth_ratios(analysis))
    if wording:
        grounding["unverified"] = (grounding["unverified"] + wording)[:12]
        grounding["grounded"] = False
    grounding["wording_issues"] = wording
    result = {
        "mode": mode,
        "understanding": understanding,
        "report": report,
        "meta": {
            "provider": "groq",
            "models": sorted(used_models),
            # Which model wrote the briefing itself; a fallback means the
            # preferred model was unavailable (rate limit / capacity).
            "analyst_model": reply2.model,
            "analyst_fallback": reply2.model != settings.groq_models[0],
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "duration_ms": int((time.perf_counter() - started) * 1000),
            "grounding": grounding,
            "cached": False,
        },
    }
    _report_cache.set(cache_key, result)
    log.info(
        "ai_analyst_report",
        mode=mode,
        models=result["meta"]["models"],
        duration_ms=result["meta"]["duration_ms"],
        unverified=len(grounding["unverified"]),
    )
    return result


_SURVIVAL_WORDS = re.compile(r"negative equity|insolv|liabilities exceed|runway|run out of cash|cash crunch|cash shortfall", re.I)


def _enforce_survival_severity(report: Dict[str, Any], survival: Dict[str, Any]) -> None:
    """Survival problems are high severity and come first, whatever the model said."""
    runway = survival.get("runway_months")
    critical = bool(survival.get("negative_equity")) or (runway is not None and runway < 6)
    if not critical:
        return
    items = report.get("needs_attention") or []
    for it in items:
        if _SURVIVAL_WORDS.search(f"{it.get('point', '')} {it.get('evidence', '')}"):
            it["severity"] = "high"
    items.sort(key=lambda it: not _SURVIVAL_WORDS.search(f"{it.get('point', '')} {it.get('evidence', '')}"))


def explain_chat_answer(
    *,
    question: str,
    deterministic_answer: str,
    evidence_lines: List[str],
    analysis_mode: Optional[str],
    business_context: str,
) -> Optional[str]:
    """Analyst-style rewrite of a chat answer. Returns ``None`` if it can't be trusted."""
    index = NumberIndex()
    index.add_text(deterministic_answer)
    for line in evidence_lines:
        index.add_text(line)
    index.add_text(business_context)

    reply = groq_client.chat(
        [
            {"role": "system", "content": CHAT_SYSTEM},
            {
                "role": "user",
                "content": (
                    f"Analysis mode: {analysis_mode or 'self_analysis'}\n"
                    f"Business background: {business_context or 'not available'}\n\n"
                    f"Question: {question}\n\n"
                    f"Verified answer from the analytics engine:\n{deterministic_answer}\n\n"
                    "Evidence:\n" + "\n".join(evidence_lines[:12])
                ),
            },
        ],
        json_mode=False,
        temperature=0.3,
        max_tokens=700,
        models=get_settings().groq_fast_models,  # chat should feel instant
    )
    text = reply.content.strip()
    if not text:
        return None
    grounding = check_grounding([text], index)
    if not grounding["grounded"]:
        log.warning("ai_chat_ungrounded_numbers", unverified=grounding["unverified"])
        return None
    return text


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _cache_key(analysis: Dict[str, Any], datasets: Sequence[DatasetInput]) -> str:
    settings = get_settings()
    payload = json.dumps(
        {
            "ids": [row.get("id") for _, row, _ in datasets],
            "analysis": analysis,
            "models": settings.groq_models,
        },
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _as_list(value: Any) -> List[Any]:
    if isinstance(value, list):
        return value
    if value in (None, ""):
        return []
    return [value]


def _as_str(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return json.dumps(value, ensure_ascii=False)


def _is_json_debris(text: str, fields: Sequence[str]) -> bool:
    """A model sometimes emits a broken array like ["Point", "{", "point", ":"].

    Those fragments (bare punctuation, or a field name on its own) are not
    findings and must not be shown as bullet points.
    """
    s = text.strip().strip('"').strip()
    if len(s) < 3 or not re.search(r"[A-Za-z0-9]", s):
        return True
    return s.lower() in {f.lower() for f in fields}


_PRIORITIES = {"high", "medium", "low"}
_VERDICTS = {"strong", "stable", "mixed", "weak", "critical"}


def _normalise_understanding(raw: Dict[str, Any]) -> Dict[str, Any]:
    fields = []
    for f in _as_list(raw.get("key_fields"))[:12]:
        if isinstance(f, dict) and f.get("field"):
            fields.append({
                "field": _as_str(f.get("field")),
                "meaning": _as_str(f.get("meaning")),
                "why_it_matters": _as_str(f.get("why_it_matters")),
            })
    return {
        "business_summary": _as_str(raw.get("business_summary")),
        "revenue_model": _as_str(raw.get("revenue_model")),
        "industry": _as_str(raw.get("industry")),
        "what_a_row_is": _as_str(raw.get("what_a_row_is")),
        "entities": _as_str(raw.get("entities")),
        "time_coverage": _as_str(raw.get("time_coverage")),
        "key_fields": fields,
        "how_to_read_totals": _as_str(raw.get("how_to_read_totals")),
        "data_caveats": [_as_str(c) for c in _as_list(raw.get("data_caveats"))[:5] if c],
    }


def _normalise_report(raw: Dict[str, Any]) -> Dict[str, Any]:
    def items(key: str, fields: Sequence[str], limit: int) -> List[Dict[str, str]]:
        out = []
        for it in _as_list(raw.get(key))[:limit]:
            if isinstance(it, dict):
                out.append({f: _as_str(it.get(f)) for f in fields})
            elif isinstance(it, str) and not _is_json_debris(it, fields):
                out.append({fields[0]: it.strip(), **{f: "" for f in fields[1:]}})
        return out

    verdict = _as_str(raw.get("verdict")).lower()
    report = {
        "headline": _as_str(raw.get("headline")),
        "verdict": verdict if verdict in _VERDICTS else "mixed",
        "verdict_reason": _as_str(raw.get("verdict_reason")),
        "executive_summary": _as_str(raw.get("executive_summary")),
        "key_numbers": items("key_numbers", ("label", "value", "meaning"), 6),
        "story": items("story", ("title", "explanation"), 5),
        "working_well": items("working_well", ("point", "evidence"), 6),
        "needs_attention": items("needs_attention", ("point", "evidence", "why_it_matters", "severity"), 6),
        "actions": items("actions", ("action", "why", "expected_impact", "priority", "timeframe"), 8),
        "questions_to_ask": [_as_str(q) for q in _as_list(raw.get("questions_to_ask"))[:5] if q],
        "limitations": [_as_str(q) for q in _as_list(raw.get("limitations"))[:4] if q],
    }
    for it in report["needs_attention"]:
        it["severity"] = it["severity"].lower() if it["severity"].lower() in _PRIORITIES else "medium"
    for it in report["actions"]:
        it["priority"] = it["priority"].lower() if it["priority"].lower() in _PRIORITIES else "medium"
    return report
