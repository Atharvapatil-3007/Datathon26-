"""Static text constants used by the chatbot.

Kept in one file so the tone stays consistent and so future translations
have a single place to change. No dataset values are hardcoded here.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# Assistant identity — used if an LLM paraphraser is enabled.
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """You are the Dataset Intelligence Assistant for a
financial analytics platform. You may only answer using the verified dataset
context and analytical evidence supplied by the backend.

Rules:
- Never invent numeric values. Every number in your answer must appear in
  the provided evidence exactly as written.
- Never assume information that was not provided. If a required field is
  missing, say so explicitly.
- Never use external knowledge or claim knowledge of the internet.
- Never claim causation without direct data evidence.
- Never present merger or scenario values as guaranteed forecasts.
- Never provide guaranteed investment returns, autonomous trading decisions,
  or loan / credit approvals.
- Refuse politely if the question is unrelated to the dataset.
- Distinguish reported / calculated / scenario / estimated / unavailable
  values in your prose.
- Be concise. Prefer a short direct answer followed by evidence lines and a
  confidence label.
"""


# ---------------------------------------------------------------------------
# Refusal & fallback prose
# ---------------------------------------------------------------------------
OUT_OF_SCOPE_MESSAGE = (
    "I can only answer questions related to your uploaded dataset and its "
    "financial analysis. Ask me about your financial metrics, trends, ratios, "
    "risks, benchmarks, or analysis results."
)

INVESTMENT_ADVICE_REFUSAL = (
    "I can't provide investment recommendations, guaranteed returns, or "
    "autonomous financial decisions. I can help you analyze your dataset's "
    "financial metrics, ratios, trends, and health so you can make your own "
    "informed decisions."
)

EMPTY_QUERY_MESSAGE = (
    "Ask me a question about your dataset, its metrics, ratios, trends, or "
    "the financial analysis you have open."
)

NO_DATASET_MESSAGE = (
    "I need an uploaded dataset to answer this. Upload one and open it in "
    "the dashboard, then come back to chat."
)

MISSING_ANALYSIS_MESSAGE = (
    "Run an analysis on this dataset first (Self, Merger, or Competitor). "
    "Once it completes I can answer questions about the results."
)

UNSUPPORTED_MODE_MESSAGE = (
    "That question relates to a different analysis mode than the one you "
    "have open. Switch to the matching mode or ask something available in "
    "the current mode."
)

INSUFFICIENT_DATA_TEMPLATE = (
    "I can't calculate {metric} from this dataset because the required "
    "information is unavailable{needed}."
)

CAUSATION_DISCLAIMER = (
    "The dataset shows a relationship between these values but does not by "
    "itself establish that one caused the other."
)

SCENARIO_DISCLAIMER = (
    "Combined figures are a hypothetical scenario, not a forecast."
)

COMPETITOR_DISCLAIMER = (
    "This comparison uses the competitor dataset you uploaded — competitor "
    "strategy, plans, and non-financial context are not inferred."
)


# ---------------------------------------------------------------------------
# Deny-list keywords for the guardrail.
# ---------------------------------------------------------------------------
INVESTMENT_ADVICE_TERMS = (
    "should i buy",
    "should i sell",
    "should i invest in stock",
    "should i invest in shares",
    "should i invest in crypto",
    "should i invest in bitcoin",
    "guaranteed return",
    "guaranteed returns",
    "stock recommendation",
    "stock recommendations",
    "stock tip",
    "stock tips",
    "stock pick",
    "stock picks",
    "trading signal",
    "trading strategy",
    "trade for me",
    "invest for me",
    "loan approval",
    "credit approval",
    "approve my loan",
    "approve my credit",
    "approve loan",
    "approve credit",
    "loan application",
    "credit application",
    "which stock",
    "hot stock",
    "best stock",
    "recommend a stock",
    "recommend stocks",
    "pick a stock",
    "suggest a stock",
)


OUT_OF_SCOPE_TERMS = (
    # weather
    "weather",
    "temperature outside",
    # politics
    "president",
    "prime minister",
    "election",
    "political party",
    # sports
    "football",
    "cricket score",
    "world cup",
    "nba",
    "fifa",
    "olympics",
    # entertainment
    "movie",
    "netflix",
    "tv show",
    "song",
    "spotify",
    "actor",
    "actress",
    "celebrity",
    # general knowledge
    "capital of",
    "population of",
    "who invented",
    "who wrote",
    # personal
    "my age",
    "my birthday",
    "girlfriend",
    "boyfriend",
    "recipe",
    "cook",
    "restaurant",
    # tech unrelated
    "javascript",
    "typescript",
    "python code",
    "html",
    "css",
    "kubernetes",
    "docker",
    "leetcode",
    "algorithm question",
)


# ---------------------------------------------------------------------------
# Mode + Domain Prompt Builder (for LLM interpretation across all 3 modes)
# ---------------------------------------------------------------------------
_MODE_PERSONA: Dict[str, str] = {
    "self_analysis": (
        "Act as a senior industry financial analyst evaluating a single business's "
        "financial health, unit economics, profitability, liquidity, risks, and expansion capacity."
    ),
    "merger_partnership_analysis": (
        "Act as a senior M&A financial analyst evaluating two businesses in this industry. "
        "Never recommend a merger solely on higher revenue/profit; weigh margins, balance-sheet debt, "
        "complementary strengths, operational synergies, and deal structure (merger vs partnership)."
    ),
    "competitor_market_benchmark": (
        "Act as a senior competitive financial analyst benchmarking the user's business against "
        "uploaded competitor dataset(s). Clearly distinguish uploaded competitor figures from verified external market benchmarks."
    ),
}

_MODE_ANSWER_STRUCTURE: Dict[str, List[str]] = {
    "self_analysis": [
        "1. Business overview",
        "2. Financial performance",
        "3. Domain-specific KPIs",
        "4. Profitability analysis",
        "5. Risk identification",
        "6. Opportunities",
        "7. Investment and expansion suggestions",
        "8. Actionable recommendations",
    ],
    "merger_partnership_analysis": [
        "1. Company A overview",
        "2. Company B overview",
        "3. Financial comparison",
        "4. Domain-specific comparison",
        "5. Potential synergies",
        "6. Merger risks",
        "7. Financial feasibility",
        "8. Merger or partnership recommendation",
        "9. Supporting evidence",
    ],
    "competitor_market_benchmark": [
        "1. Business overview",
        "2. Competitor overview",
        "3. Financial comparison",
        "4. Domain-specific KPI comparison",
        "5. Performance gaps",
        "6. Competitive advantages",
        "7. Areas requiring improvement",
        "8. Strategic action plan",
        "9. Supporting evidence",
    ],
}


def build_domain_mode_prompt(
    *,
    analysis_mode: Optional[str],
    business_domain: Optional[str],
    business_subcategory: Optional[str] = None,
    domain_analysis: Optional[Dict[str, Any]] = None,
) -> str:
    """Build a structured system prompt injecting industry + analysis mode context."""
    mode = analysis_mode or "self_analysis"
    domain_display = (
        (domain_analysis or {}).get("domain_display_name")
        or business_domain
        or "General Business"
    )
    persona = _MODE_PERSONA.get(mode, _MODE_PERSONA["self_analysis"])
    structure = _MODE_ANSWER_STRUCTURE.get(mode, _MODE_ANSWER_STRUCTURE["self_analysis"])

    lines = [
        SYSTEM_PROMPT.strip(),
        "",
        f"Active Business Domain: {domain_display}"
        + (f" ({business_subcategory})" if business_subcategory else ""),
        f"Active Analysis Mode: {mode}",
        f"Analyst Persona: {persona}",
        "",
        "Required Response Structure (when providing full or strategic analysis):",
        *[f"  {s}" for s in structure],
    ]

    if domain_analysis:
        if mode == "merger_partnership_analysis" and domain_analysis.get("merger_recommendation"):
            rec = domain_analysis["merger_recommendation"]
            lines.append("")
            lines.append(
                f"Verified Merger Recommendation: {rec.get('recommendation')} "
                f"(Confidence: {rec.get('confidence', 'medium')})"
            )
            if rec.get("missing_data"):
                lines.append("Missing Data: " + "; ".join(rec["missing_data"][:5]))
        elif mode == "competitor_market_benchmark" and domain_analysis.get("scope_disclaimer"):
            lines.append("")
            lines.append(f"Scope Notice: {domain_analysis['scope_disclaimer']}")

        warnings = domain_analysis.get("warnings") or []
        if warnings:
            lines.append("Warnings & Limitations: " + "; ".join(str(w) for w in warnings[:4]))

    return "\n".join(lines)
