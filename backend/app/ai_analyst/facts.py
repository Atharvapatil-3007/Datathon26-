"""Build the fact sheet the AI analyst agents reason over, and check that
numbers in their answers can be traced back to it.

The fact sheet is compact plain text (token-efficient) and contains:

* the dataset's structure — every column with type, coverage and stats;
* a few real sample rows so the model can see what a record looks like;
* computed segment facts (per company / entity breakdown, time coverage)
  that a human analyst would look at first;
* the platform's own analysis results (metrics, ratios, health score,
  risks, strengths, recommendations, comparisons ...).

Only facts present here may be quoted as numbers by the agents; the
grounding check flags any number in the output it cannot trace back.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd
from app.analysis.periods import safe_to_datetime


MAX_COLUMNS = 100
MAX_SAMPLE_ROWS = 2
MAX_FACT_CHARS = 60_000


# ---------------------------------------------------------------------------
# Number formatting / parsing
# ---------------------------------------------------------------------------
def fmt_num(value: Any) -> str:
    """Human-friendly number: 26,118,453,254 -> '26.12B'."""
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return str(value)
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    if math.isnan(v) or math.isinf(v):
        return "n/a"
    a = abs(v)
    if a >= 1e9:
        return f"{v / 1e9:.2f}B"
    if a >= 1e6:
        return f"{v / 1e6:.2f}M"
    if a >= 1e4:
        return f"{v / 1e3:.1f}K"
    if a >= 100 or v == int(v):
        return f"{v:,.0f}" if v == int(v) else f"{v:,.1f}"
    return f"{v:.2f}"


_NUM_TOKEN = re.compile(
    r"(?<![\w.])(-?\(?[$₹€£]?\s?-?\d+(?:,\d{2,3})*(?:\.\d+)?)\s*(%|x|bn|b|billion|m|mn|million|k|thousand|cr|crore|l|lakh)?(?![\w])",
    re.I,
)
_SCALE = {
    "b": 1e9, "bn": 1e9, "billion": 1e9,
    "m": 1e6, "mn": 1e6, "million": 1e6,
    "k": 1e3, "thousand": 1e3,
    "cr": 1e7, "crore": 1e7,
    "l": 1e5, "lakh": 1e5,
}


def extract_numbers(text: str) -> List[Tuple[str, float]]:
    """Return ``(raw_token, value)`` pairs for every number in ``text``."""
    out: List[Tuple[str, float]] = []
    for m in _NUM_TOKEN.finditer(text or ""):
        raw_num, suffix = m.group(1), (m.group(2) or "").lower()
        cleaned = re.sub(r"[^\d.\-]", "", raw_num.replace(",", ""))
        if cleaned in ("", "-", ".", "-."):
            continue
        try:
            value = float(cleaned)
        except ValueError:
            continue
        if raw_num.startswith("(") or raw_num.startswith("-("):
            value = -abs(value)
        value *= _SCALE.get(suffix, 1.0)
        out.append((m.group(0).strip(), value))
    return out


class NumberIndex:
    """Set of known fact values for approximate membership tests."""

    def __init__(self) -> None:
        self._values: List[float] = []

    def add(self, value: Any) -> None:
        try:
            v = float(value)
        except (TypeError, ValueError):
            return
        if math.isnan(v) or math.isinf(v):
            return
        self._values.append(v)

    def add_text(self, text: str) -> None:
        for _, v in extract_numbers(text):
            self.add(v)

    def __len__(self) -> int:
        return len(self._values)

    def contains(self, value: float) -> bool:
        # Small integers (counts, months, ranks) and calendar years are always fine.
        if float(value).is_integer() and (abs(value) <= 24 or 1900 <= value <= 2100):
            return True
        for known in self._values:
            for candidate in (known, abs(known)):
                if _close(value, candidate) or _close(abs(value), candidate):
                    return True
                # Ratios shown as percentages and vice versa (0.25 <-> 25%).
                if _close(value, candidate * 100) or _close(value * 100, candidate):
                    return True
        return False


def _close(a: float, b: float) -> bool:
    if a == b:
        return True
    scale = max(abs(a), abs(b))
    if scale < 1:
        return abs(a - b) <= 0.051
    return abs(a - b) / scale <= 0.02  # rounding to 2-3 significant digits


def check_grounding(texts: Iterable[str], index: NumberIndex) -> Dict[str, Any]:
    """Find numbers in ``texts`` that cannot be traced back to the facts."""
    checked = 0
    unverified: List[str] = []
    for text in texts:
        for raw, value in extract_numbers(text):
            checked += 1
            if not index.contains(value) and raw not in unverified:
                unverified.append(raw)
    return {"numbers_checked": checked, "unverified": unverified[:12], "grounded": not unverified}


# ---------------------------------------------------------------------------
# Wording check: "doubled", "tripled", "halved" must match the real change
# ---------------------------------------------------------------------------
_MULTIPLIER_WORDS = {
    "doubled": (1.8, 2.25), "doubling": (1.8, 2.25),
    "tripled": (2.6, 3.4), "trebled": (2.6, 3.4),
    "quadrupled": (3.5, 4.5),
    "halved": (0.4, 0.6),
}
_METRIC_WORDS = {
    "revenue": "revenue", "sales": "revenue", "turnover": "revenue",
    "net profit": "net_profit", "profit": "net_profit", "earnings": "net_profit",
    "customers": "customers", "cash": "cash",
    "expenses": "operating_expenses", "costs": "operating_expenses",
}
_CLAIM = re.compile(
    r"\b(?P<m1>revenue|sales|turnover|net profit|profit|earnings|customers|cash|expenses|costs)\b[^.;]{0,40}?"
    r"\b(?P<w1>doubled|doubling|tripled|trebled|quadrupled|halved)\b"
    r"|\b(?P<w2>doubled|tripled|trebled|quadrupled|halved)\b\s+(?:its\s+|their\s+|the\s+)?"
    r"(?P<m2>revenue|sales|turnover|net profit|profit|earnings|customers|cash|expenses|costs)\b",
    re.I,
)


def growth_ratios(analysis: Dict[str, Any]) -> Dict[str, float]:
    """``{metric_id: last / first}`` from the period series in the analysis."""
    out: Dict[str, float] = {}
    sources = list(analysis.get("metrics") or []) + list((analysis.get("primary_entity") or {}).get("metrics") or [])
    for m in sources:
        series = m.get("period_series") or {}
        mid = m.get("metric_id")
        if not mid or mid in out or not isinstance(series, dict) or len(series) < 2:
            continue
        keys = sorted(series)
        first, last = series[keys[0]], series[keys[-1]]
        if isinstance(first, (int, float)) and isinstance(last, (int, float)) and first > 0 and last >= 0:
            out[mid] = last / first
    return out


def check_multiplier_claims(texts: Iterable[str], growth: Dict[str, float]) -> List[str]:
    """Phrases like "doubled revenue" that contradict the data's own change."""
    bad: List[str] = []
    for text in texts:
        for m in _CLAIM.finditer(text or ""):
            word = (m.group("w1") or m.group("w2")).lower()
            metric = _METRIC_WORDS[(m.group("m1") or m.group("m2")).lower()]
            ratio = growth.get(metric)
            lo, hi = _MULTIPLIER_WORDS[word]
            if ratio is not None and not (lo <= ratio <= hi):
                note = f"'{m.group(0).strip()}' (actual change x{ratio:.2f})"
                if note not in bad:
                    bad.append(note)
    return bad


def iter_strings(value: Any) -> Iterable[str]:
    """Yield every string inside a nested JSON-like structure."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from iter_strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from iter_strings(v)


# ---------------------------------------------------------------------------
# Dataset facts
# ---------------------------------------------------------------------------
def dataset_facts(
    row: Dict[str, Any],
    df: Optional[pd.DataFrame],
    index: NumberIndex,
    *,
    role: str = "Primary",
    detailed: bool = True,
) -> str:
    """Facts about one dataset. ``detailed=False`` omits the column list and
    sample rows (used for the analyst agent, which already has the data
    understanding and needs a smaller prompt)."""
    profile = row.get("profile") or {}
    overview = profile.get("overview") or {}
    quality = profile.get("quality") or {}
    name = row.get("original_filename") or row.get("filename") or row.get("id")

    lines: List[str] = [f"## {role} dataset: {name}"]
    rows = overview.get("rows", row.get("row_count"))
    cols = overview.get("columns", row.get("column_count"))
    lines.append(f"Rows: {rows} | Columns: {cols}")
    index.add(rows)
    index.add(cols)
    if quality:
        lines.append(f"Data quality score: {quality.get('overall_score')} / 100 (grade {quality.get('grade')})")
        index.add(quality.get("overall_score"))

    # --- columns ---------------------------------------------------------
    col_profiles = profile.get("column_profiles") or []
    if detailed and col_profiles:
        lines.append("")
        lines.append("### Columns (name | type | unique | missing | stats or sample values)")
        for c in col_profiles[:MAX_COLUMNS]:
            lines.append(_column_line(c, index))
        if len(col_profiles) > MAX_COLUMNS:
            lines.append(f"... {len(col_profiles) - MAX_COLUMNS} more columns omitted")
    elif detailed:
        schema_cols = (row.get("schema") or {}).get("columns") or []
        lines.append("Columns: " + ", ".join(c.get("name", "?") for c in schema_cols[:MAX_COLUMNS]))

    if df is not None and not df.empty:
        seg = _segment_facts(df, col_profiles, index)
        if seg:
            lines.append("")
            lines.extend(seg)
        if detailed:
            lines.append("")
            lines.append(f"### Sample rows ({min(MAX_SAMPLE_ROWS, len(df))} of {len(df)})")
            for rec in _sample_rows(df, col_profiles):
                lines.append(json.dumps(rec, default=str, ensure_ascii=False))

    return "\n".join(lines)


def _column_line(c: Dict[str, Any], index: NumberIndex) -> str:
    name = c.get("name")
    ctype = c.get("column_class") or c.get("inferred_type") or "?"
    unique = c.get("unique_count")
    missing = c.get("missing_ratio") or 0
    parts = [str(name), str(ctype), f"{unique} unique", f"{missing * 100:.0f}% missing"]
    stats = c.get("statistics") or {}
    if ctype == "numerical" and stats:
        for key in ("sum", "mean", "min", "max", "latest_value"):
            if stats.get(key) is not None:
                index.add(stats[key])
        parts.append(
            f"sum {fmt_num(stats.get('sum'))}, mean {fmt_num(stats.get('mean'))}, "
            f"min {fmt_num(stats.get('min'))}, max {fmt_num(stats.get('max'))}"
        )
    else:
        samples = c.get("top_values") or []
        if samples and isinstance(samples, list) and isinstance(samples[0], dict):
            vals = [str(s.get("value"))[:40] for s in samples[:5]]
        else:
            vals = [str(v)[:40] for v in (c.get("sample_values") or [])]
            vals = list(dict.fromkeys(vals))[:5]
        if vals:
            parts.append("e.g. " + ", ".join(vals))
    return " | ".join(parts)


_ENTITY_HINTS = ("company", "entity", "firm", "branch", "store", "project", "client", "customer", "region", "segment", "name")
_REVENUE_HINTS = ("revenue", "sales", "turnover", "income")
_PROFIT_HINTS = ("net_profit", "net profit", "profit", "net_income")


def _segment_facts(df: pd.DataFrame, col_profiles: Sequence[Dict[str, Any]], index: NumberIndex) -> List[str]:
    lines: List[str] = []
    cols_lower = {c.lower(): c for c in df.columns}

    # Time coverage
    date_col = next(
        (c.get("name") for c in col_profiles if c.get("column_class") in ("datetime", "date") and c.get("name") in df.columns),
        None,
    )
    if date_col:
        dates = safe_to_datetime(df[date_col], date_col, df).dropna()
        if not dates.empty:
            periods = dates.dt.to_period("M").nunique()
            lines.append(
                f"Time coverage ({date_col}): {dates.min().date()} to {dates.max().date()} — {periods} distinct months"
            )
            index.add(periods)

    # Entity breakdown — the first low-cardinality identifier-like column.
    entity_col = None
    for c in col_profiles:
        n, unique = str(c.get("name", "")), c.get("unique_count") or 0
        if n in df.columns and 2 <= unique <= 60 and any(h in n.lower() for h in _ENTITY_HINTS):
            if c.get("column_class") in ("categorical", "identifier", "text", None) or df[n].dtype == object:
                entity_col = n
                if "name" in n.lower():
                    break
    revenue_col = next((cols_lower[k] for k in cols_lower if any(h == k or k.startswith(h) for h in _REVENUE_HINTS)), None)
    profit_col = next((cols_lower[k] for k in cols_lower if k in _PROFIT_HINTS), None)

    if entity_col:
        n_entities = df[entity_col].nunique()
        index.add(n_entities)
        lines.append(
            f"The data contains {n_entities} distinct values of '{entity_col}' — each is a separate entity; "
            f"platform totals below are AGGREGATED across all of them unless stated otherwise."
        )
        agg_cols = [c for c in (revenue_col, profit_col) if c and pd.api.types.is_numeric_dtype(df[c])]
        if agg_cols:
            grouped = df.groupby(entity_col)[agg_cols].sum(numeric_only=True)
            grouped["rows"] = df.groupby(entity_col).size()
            sort_col = agg_cols[0]
            grouped = grouped.sort_values(sort_col, ascending=False)
            lines.append(f"### Breakdown by {entity_col} (sum over all periods, top 12 by {sort_col})")
            for name, rec in grouped.head(12).iterrows():
                vals = []
                for c in agg_cols:
                    index.add(rec[c])
                    vals.append(f"{c} {fmt_num(rec[c])}")
                if revenue_col in agg_cols and profit_col in agg_cols and rec[revenue_col]:
                    margin = rec[profit_col] / rec[revenue_col] * 100
                    index.add(margin)
                    vals.append(f"net margin {margin:.1f}%")
                lines.append(f"- {name}: " + ", ".join(vals) + f" ({int(rec['rows'])} rows)")
            if profit_col in agg_cols:
                loss_makers = int((grouped[profit_col] < 0).sum())
                lines.append(f"Entities with negative total {profit_col}: {loss_makers} of {len(grouped)}")

    # Other informative low-cardinality categoricals (sector, city, scenario ...)
    cats = [
        c for c in col_profiles
        if c.get("column_class") == "categorical" and c.get("name") in df.columns
        and c.get("name") != entity_col and 2 <= (c.get("unique_count") or 0) <= 12
    ][:4]
    for c in cats:
        counts = df[c["name"]].value_counts().head(6)
        lines.append(f"'{c['name']}' distribution: " + ", ".join(f"{k} ({v} rows)" for k, v in counts.items()))
    return lines


def _sample_rows(df: pd.DataFrame, col_profiles: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    # Spread samples across the file so different entities / periods show up.
    n = len(df)
    picks = sorted({0, n - 1})[:MAX_SAMPLE_ROWS]
    out = []
    for i in picks:
        rec = {}
        for k, v in df.iloc[i].items():
            if isinstance(v, float):
                rec[str(k)] = None if math.isnan(v) else round(v, 3)
            else:
                rec[str(k)] = str(v)[:40] if v is not None else None
        out.append(rec)
    return out


# ---------------------------------------------------------------------------
# Analysis-result facts
# ---------------------------------------------------------------------------
def analysis_facts(analysis: Dict[str, Any], index: NumberIndex) -> str:
    lines: List[str] = ["## Platform analysis results"]
    mode = analysis.get("mode")
    lines.append(f"Mode: {mode}")
    for key, label in (("primary_entity", "Primary"), ("secondary_entity", "Secondary / competitor"), ("market_entity", "Market")):
        ent = analysis.get(key)
        if ent:
            lines.append(f"{label} entity: {ent.get('display_name')}")

    if analysis.get("summary_text"):
        lines.append(f"Engine summary: {analysis['summary_text']}")
        index.add_text(analysis["summary_text"])

    health = analysis.get("financial_health")
    if health:
        lines.append("")
        score = health.get("overall_score", health.get("score"))
        lines.append(f"### Financial health score: {score} / 100 (grade {health.get('grade')})")
        index.add(score)
        for note in (health.get("notes") or [])[:4]:
            lines.append(f"Note: {note}")
            index.add_text(str(note))
        dims = health.get("dimensions") or health.get("pillars") or {}
        if isinstance(dims, dict):
            for k, v in dims.items():
                val = v.get("score") if isinstance(v, dict) else v
                index.add(val)
                lines.append(f"- {k}: {val}")
        elif isinstance(dims, list):
            for d in dims:
                if isinstance(d, dict):
                    index.add(d.get("score"))
                    lines.append(f"- {d.get('name') or d.get('dimension')}: {d.get('score')}")

    for section, title in (("metrics", "Key metrics"), ("ratios", "Ratios")):
        items = [m for m in analysis.get(section) or [] if m.get("value") is not None and m.get("status") != "unavailable"]
        if not items:
            continue
        lines.append("")
        lines.append(f"### {title} (value | status | trend)")
        for m in items[:40]:
            lines.append(_metric_line(m, index))

    # In merger / benchmark runs each counterparty carries its own metrics.
    if mode != "self_analysis":
        for key in ("secondary_entity", "market_entity"):
            ent = analysis.get(key) or {}
            items = [m for m in ent.get("metrics") or [] if m.get("value") is not None and m.get("status") != "unavailable"]
            if items:
                lines.append("")
                lines.append(f"### Metrics for {ent.get('display_name')}")
                for m in items[:25]:
                    lines.append(_metric_line(m, index))

    for section, title in (
        ("strengths", "Strengths detected"),
        ("weaknesses", "Weaknesses detected"),
        ("opportunities", "Opportunities detected"),
    ):
        items = analysis.get(section) or []
        if items:
            lines.append("")
            lines.append(f"### {title}")
            for s in items[:12]:
                lines.append(f"- {s}")
                index.add_text(str(s))

    risks = analysis.get("risks") or []
    if risks:
        lines.append("")
        lines.append("### Risks detected")
        for r in risks[:12]:
            lines.append(f"- [{r.get('severity')}] {r.get('title')}: {r.get('description')}")
            index.add_text(f"{r.get('title')} {r.get('description')}")

    survival = analysis.get("survival") or {}
    if survival.get("cash") is not None or survival.get("negative_equity"):
        lines.append("")
        lines.append("### Survival check (cash runway and solvency)")
        if survival.get("runway_months") is not None:
            lines.append(
                f"- Cash runway: {survival['runway_months']:.2f} months "
                f"(cash {fmt_num(survival.get('cash'))}, burn {fmt_num(survival.get('monthly_burn'))} per month)"
            )
            index.add(survival["runway_months"])
            index.add(survival.get("monthly_burn"))
        elif survival.get("monthly_burn") is not None and survival["monthly_burn"] <= 0:
            lines.append("- Not burning cash: recent periods were profitable / cash-generative.")
        if survival.get("negative_equity"):
            lines.append(f"- NEGATIVE EQUITY: {fmt_num(survival.get('equity'))} (liabilities exceed assets).")
        for key in ("inventory_change_pct", "revenue_change_pct"):
            if survival.get(key) is not None:
                lines.append(f"- {key.replace('_', ' ')}: {survival[key]:+.1f}%")
                index.add(survival[key])

    fc = ((analysis.get("forecasting") or {}).get("primary") or {}).get("revenue") or {}
    if fc.get("status") == "estimated" and fc.get("periods"):
        base = (fc.get("scenarios") or {}).get("base") or []
        lines.append("")
        lines.append("### Revenue forecast (estimate, 12-month totals)")
        if fc.get("last_12_months_actual") is not None:
            lines.append(f"- Last 12 months actual: {fmt_num(fc['last_12_months_actual'])}")
            index.add(fc["last_12_months_actual"])
        for period, value in list(zip(fc["periods"], base))[:2]:
            lines.append(f"- {period} (base case): {fmt_num(value)}")
            index.add(value)

    for section, title in (("insights", "Engine insights"), ("recommendations", "Engine recommendations")):
        items = analysis.get(section) or []
        if items:
            lines.append("")
            lines.append(f"### {title}")
            for i in items[:14]:
                lines.append(f"- [{i.get('priority')}] {i.get('text')}")
                index.add_text(str(i.get("text")))

    comps = analysis.get("comparisons") or []
    if comps:
        lines.append("")
        lines.append("### Comparison (metric | you | competitor | market | gap % | status)")
        for c in comps[:30]:
            for k in ("primary_value", "secondary_value", "market_value", "percentage_gap", "absolute_gap"):
                index.add(c.get(k))
            lines.append(
                f"- {c.get('display_name')} | {fmt_num(c.get('primary_value'))} | {fmt_num(c.get('secondary_value'))} | "
                f"{fmt_num(c.get('market_value'))} | {fmt_num(c.get('percentage_gap'))} | {c.get('status')}"
            )

    gaps = analysis.get("gaps") or []
    if gaps:
        lines.append("")
        lines.append("### Gaps to the benchmark")
        for g in gaps[:15]:
            for k in ("current_value", "benchmark_value", "percentage_gap", "near_term_target", "long_term_target"):
                index.add(g.get(k))
            lines.append(
                f"- [{g.get('priority')}] {g.get('display_name')}: current {fmt_num(g.get('current_value'))}, "
                f"benchmark {fmt_num(g.get('benchmark_value'))}, gap {fmt_num(g.get('percentage_gap'))}%"
            )

    syn = analysis.get("synergies") or []
    if syn:
        lines.append("")
        lines.append("### Potential synergies")
        for s in syn[:10]:
            lines.append(f"- ({s.get('kind')}) {s.get('title')}: {s.get('description')}")
            index.add_text(str(s.get("description")))

    scenario = analysis.get("combined_scenario")
    if scenario:
        lines.append("")
        lines.append(f"### Combined scenario: {scenario.get('label')}")
        for m in (scenario.get("metrics") or [])[:20]:
            lines.append(_metric_line(m, index))

    domain = analysis.get("domain_analysis")
    if domain:
        lines.append("")
        lines.append(f"### Industry intelligence ({domain.get('domain_display_name') or domain.get('domain')})")
        compact = _compact(domain, depth=0)
        text = json.dumps(compact, default=str, ensure_ascii=False)[:5000]
        index.add_text(text)
        lines.append(text)

    warnings = analysis.get("warnings") or []
    if warnings:
        lines.append("")
        lines.append("### Engine warnings")
        for w in warnings[:6]:
            lines.append(f"- {w}")

    conf = analysis.get("confidence") or {}
    if conf:
        lines.append(f"Engine confidence: overall {conf.get('overall')}, metric coverage {conf.get('metric_coverage')}")
        index.add(conf.get("overall"))
        index.add(conf.get("metric_coverage"))

    return "\n".join(lines)


def _metric_line(m: Dict[str, Any], index: NumberIndex) -> str:
    value = m.get("value")
    index.add(value)
    unit = m.get("unit")
    shown = f"{value:.2f}%" if unit == "percent" and isinstance(value, (int, float)) else (
        f"{value:.2f}x" if unit == "ratio" and isinstance(value, (int, float)) else fmt_num(value)
    )
    trend = ""
    series = m.get("period_series") or {}
    if isinstance(series, dict) and len(series) >= 2:
        keys = sorted(series)
        first, last = series[keys[0]], series[keys[-1]]
        index.add(first)
        index.add(last)
        trend = f"{keys[0]}: {fmt_num(first)} -> {keys[-1]}: {fmt_num(last)} ({len(keys)} periods)"
        if isinstance(first, (int, float)) and first and isinstance(last, (int, float)):
            change = (last - first) / abs(first) * 100
            index.add(change)
            trend += f", change {change:+.1f}%"
    return f"- {m.get('display_name') or m.get('metric_id')}: {shown} | {m.get('status')} | {trend or 'no series'}"


def _compact(value: Any, depth: int) -> Any:
    """Shrink a nested structure: drop long series, cap list lengths and depth."""
    if depth > 4:
        return "…"
    if isinstance(value, dict):
        out = {}
        for k, v in list(value.items())[:30]:
            if k in ("period_series", "series", "points", "rows", "raw", "column_mapping", "mapping"):
                continue
            out[k] = _compact(v, depth + 1)
        return out
    if isinstance(value, list):
        return [_compact(v, depth + 1) for v in value[:8]]
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, str):
        return value[:300]
    return value


def build_fact_sheet(
    analysis: Dict[str, Any],
    datasets: Sequence[Tuple[str, Dict[str, Any], Optional[pd.DataFrame]]],
) -> Tuple[str, str, str, NumberIndex]:
    """Return ``(data_facts, data_brief, analysis_facts, number_index)``."""
    index = NumberIndex()
    data_text = "\n\n".join(dataset_facts(row, df, index, role=role) for role, row, df in datasets)[:MAX_FACT_CHARS]
    brief = "\n\n".join(
        dataset_facts(row, df, index, role=role, detailed=False) for role, row, df in datasets
    )[:MAX_FACT_CHARS]
    analysis_text = analysis_facts(analysis, index)[:MAX_FACT_CHARS]
    return data_text, brief, analysis_text, index
