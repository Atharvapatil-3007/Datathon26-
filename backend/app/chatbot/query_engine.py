"""Query engine — turns a classified query + chat context into evidence.

Every intent has a small handler that returns an ``EvidenceBundle``. The
engine never fabricates values: if the required inputs aren't present in
the extraction/ratio/trend maps, or the requested period isn't available
in the DataFrame, the handler returns an ``UNAVAILABLE`` bundle that
clearly explains what's missing.

Note: nothing here calls an LLM. The bundle's ``headline`` field is a
short deterministic statement — the answer generator wraps it into
customer-facing prose.
"""

from __future__ import annotations

import re

import math
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd

from app.analysis.metric_registry import METRIC_REGISTRY, get_definition
from app.analysis.trend_analyzer import TrendResult
from app.analysis.types import (
    AnalysisMode,
    ComparisonRow,
    GapItem,
    LabeledMetric,
    MetricDirection,
    MetricId,
    MetricStatus,
    MetricUnit,
    Priority,
    RiskItem,
    SynergyItem,
)
from app.chatbot.context_builder import ChatContext, EntityContext
from app.utils.errors import error_reference
from app.utils.logging import get_logger
from app.analysis.periods import safe_to_datetime
from app.chatbot.types import (
    AnswerClassification,
    CalculationTrace,
    ChatEvidence,
    ChatIntent,
    ClassifiedQuery,
    ConfidenceLevel,
    EntityRef,
    EvidenceBundle,
    PeriodRef,
    QuerySlots,
)


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------
def _format_value(value: Optional[float], unit: MetricUnit) -> str:
    if value is None or (isinstance(value, float) and (math.isnan(value) or math.isinf(value))):
        return "—"
    if unit == MetricUnit.PERCENT:
        return f"{value:.2f}%"
    if unit == MetricUnit.RATIO:
        return f"{value:.2f}x"
    if unit == MetricUnit.COUNT:
        return f"{value:,.0f}"
    if unit == MetricUnit.DAYS:
        return f"{value:,.0f} days"
    # currency / unknown — no symbol because we don't know it
    return f"{value:,.2f}"


def _entity_label(ref: EntityRef, ctx: ChatContext) -> str:
    if ref == EntityRef.SECONDARY and ctx.secondary:
        return ctx.secondary.display_name
    if ref == EntityRef.MARKET and ctx.market:
        return ctx.market.display_name
    if ref == EntityRef.COMBINED:
        return "Combined scenario"
    return ctx.primary.display_name


def _entity_for(ref: EntityRef, ctx: ChatContext) -> Optional[EntityContext]:
    if ref == EntityRef.SECONDARY:
        return ctx.secondary
    if ref == EntityRef.MARKET:
        return ctx.market
    if ref == EntityRef.PRIMARY:
        return ctx.primary
    return None  # COMBINED lives on the analysis_result


def _metric_id_from_value(v: str) -> Optional[MetricId]:
    try:
        return MetricId(v)
    except ValueError:
        return None


def _def_unit(mid: MetricId) -> MetricUnit:
    return METRIC_REGISTRY[mid].unit


def _classification_for_status(status: MetricStatus) -> AnswerClassification:
    return {
        MetricStatus.REPORTED: AnswerClassification.REPORTED,
        MetricStatus.CALCULATED: AnswerClassification.CALCULATED,
        MetricStatus.SCENARIO: AnswerClassification.SCENARIO,
        MetricStatus.ESTIMATED: AnswerClassification.ESTIMATED,
        MetricStatus.UNAVAILABLE: AnswerClassification.UNAVAILABLE,
    }.get(status, AnswerClassification.INFORMATIONAL)


def _confidence_from_coverage(coverage: float) -> ConfidenceLevel:
    if coverage >= 0.75:
        return ConfidenceLevel.HIGH
    if coverage >= 0.4:
        return ConfidenceLevel.MEDIUM
    if coverage > 0:
        return ConfidenceLevel.LOW
    return ConfidenceLevel.NONE


# ---------------------------------------------------------------------------
# Public entrypoint
# ---------------------------------------------------------------------------
def answer(query: ClassifiedQuery, context: ChatContext) -> EvidenceBundle:
    """Return the evidence bundle for one classified query."""
    intent = query.intent

    dispatchers = {
        ChatIntent.GREETING: _handle_greeting,
        ChatIntent.HELP: _handle_help,
        ChatIntent.DATASET_OVERVIEW: _handle_dataset_overview,
        ChatIntent.COLUMN_LOOKUP: _handle_columns,
        ChatIntent.DATA_QUALITY: _handle_data_quality,
        ChatIntent.PERIOD_RANGE: _handle_period_range,
        ChatIntent.METRIC_LOOKUP: _handle_metric_lookup,
        ChatIntent.RATIO_LOOKUP: _handle_ratio_lookup,
        ChatIntent.PERIOD_COMPARISON: _handle_period_comparison,
        ChatIntent.TREND_ANALYSIS: _handle_trend,
        ChatIntent.FINANCIAL_HEALTH: _handle_health,
        ChatIntent.RISK_ANALYSIS: _handle_risks,
        ChatIntent.STRENGTH_ANALYSIS: _handle_strengths,
        ChatIntent.OPPORTUNITY_ANALYSIS: _handle_opportunities,
        ChatIntent.WEAKNESS_ANALYSIS: _handle_weaknesses,
        ChatIntent.RECOMMENDATION: _handle_recommendations,
        ChatIntent.EXPLANATION: _handle_explanation,
        ChatIntent.MERGER_OVERVIEW: _handle_merger_overview,
        ChatIntent.MERGER_METRIC: _handle_merger_metric,
        ChatIntent.MERGER_SYNERGY: _handle_merger_synergies,
        ChatIntent.MERGER_RISK: _handle_merger_risks,
        ChatIntent.MERGER_COMPATIBILITY: _handle_merger_compatibility,
        ChatIntent.COMPETITOR_COMPARISON: _handle_competitor_comparison,
        ChatIntent.MARKET_BENCHMARK: _handle_market_benchmark,
        ChatIntent.GAP_ANALYSIS: _handle_gaps,
        ChatIntent.ROADMAP: _handle_roadmap,
        ChatIntent.INVESTMENT_DECISION: _handle_investment_decision,
        ChatIntent.SCENARIO_ANALYSIS: _handle_scenario_analysis,
        ChatIntent.PROJECT_PERFORMANCE: _handle_project_performance,
        ChatIntent.COST_ANALYSIS: _handle_cost_analysis,
        ChatIntent.CASH_FLOW_ANALYSIS: _handle_cash_flow_analysis,
        ChatIntent.DOMAIN_REPORT: _handle_domain_report,
        ChatIntent.FORECAST: _handle_forecast,
        ChatIntent.CASH_RUNWAY: _handle_cash_runway,
        ChatIntent.PERIOD_EXTREME: _handle_period_extreme,
        ChatIntent.UNSUPPORTED: _handle_unsupported,
        ChatIntent.UNRELATED: _handle_unsupported,
    }

    handler = dispatchers.get(intent, _handle_unsupported)
    try:
        return handler(query, context)
    except Exception:  # noqa: BLE001
        ref = error_reference()
        get_logger(__name__).exception("chatbot_query_handler_failed", intent=str(intent), reference=ref)
        return EvidenceBundle(
            intent=intent,
            classification=AnswerClassification.UNAVAILABLE,
            confidence=ConfidenceLevel.NONE,
            headline="I hit an error trying to answer that question.",
            notes=[f"Server error (reference {ref})."],
        )


# ---------------------------------------------------------------------------
# Handlers — dataset understanding
# ---------------------------------------------------------------------------
def _handle_greeting(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    return EvidenceBundle(
        intent=ChatIntent.GREETING,
        classification=AnswerClassification.INFORMATIONAL,
        confidence=ConfidenceLevel.HIGH,
        headline=(
            f"Hi — I'm the assistant for {ctx.primary.display_name}. "
            f"Ask me about your metrics, trends, ratios, risks, or the "
            f"{ctx.analysis_mode.value.replace('_', ' ')} results."
        ),
    )


def _handle_help(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    tips = [
        "What was our revenue in the latest period?",
        "How financially healthy are we?",
        "What is our biggest risk?",
        "How is our net margin trending?",
    ]
    if ctx.analysis_mode == AnalysisMode.MERGER_PARTNERSHIP_ANALYSIS:
        tips = [
            "What would combined revenue look like?",
            "What synergies could exist?",
            "What are the biggest merger risks?",
            "How compatible are the two companies?",
        ]
    if ctx.analysis_mode == AnalysisMode.COMPETITOR_MARKET_BENCHMARK:
        tips = [
            "Where are we behind the competitor?",
            "What's our biggest gap?",
            "How do our margins compare?",
            "What should we improve first?",
        ]
    return EvidenceBundle(
        intent=ChatIntent.HELP,
        classification=AnswerClassification.INFORMATIONAL,
        confidence=ConfidenceLevel.HIGH,
        headline="I answer questions grounded in your uploaded dataset and its analysis.",
        notes=tips,
    )


def _handle_dataset_overview(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    profile = ctx.primary.profile
    overview = profile.get("overview") or {}
    rows = overview.get("rows")
    cols = overview.get("columns")

    evidence: List[ChatEvidence] = []
    if rows is not None:
        evidence.append(
            ChatEvidence(
                label="Rows",
                value=float(rows),
                display_value=f"{rows:,}",
                unit=MetricUnit.COUNT.value,
                source="profile",
                status=AnswerClassification.REPORTED,
            )
        )
    if cols is not None:
        evidence.append(
            ChatEvidence(
                label="Columns",
                value=float(cols),
                display_value=f"{cols:,}",
                unit=MetricUnit.COUNT.value,
                source="profile",
                status=AnswerClassification.REPORTED,
            )
        )
    q = profile.get("quality") or {}
    if q:
        evidence.append(
            ChatEvidence(
                label="Overall quality score",
                value=q.get("overall_score"),
                display_value=(
                    f"{q.get('overall_score', 0):.1f} (grade {q.get('grade', '?')})"
                ),
                unit=None,
                source="profile.quality",
                status=AnswerClassification.CALCULATED,
            )
        )

    headline = (
        f"{ctx.primary.display_name} has {rows:,} rows across {cols:,} columns."
        if rows is not None and cols is not None
        else "Dataset overview:"
    )
    return EvidenceBundle(
        intent=ChatIntent.DATASET_OVERVIEW,
        classification=AnswerClassification.REPORTED,
        confidence=ConfidenceLevel.HIGH if evidence else ConfidenceLevel.LOW,
        headline=headline,
        evidence=evidence,
        notes=[profile.get("summary_text")] if profile.get("summary_text") else [],
    )


def _handle_columns(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    profile = ctx.primary.profile
    cols = profile.get("column_profiles") or []
    if not cols:
        return _empty_bundle(
            ChatIntent.COLUMN_LOOKUP,
            "The dataset profile does not contain any column information.",
        )
    evidence = [
        ChatEvidence(
            label=c.get("name", "?"),
            display_value=f"{c.get('name')} ({c.get('column_class', 'unknown')})",
            source="profile.column_profiles",
            status=AnswerClassification.REPORTED,
        )
        for c in cols[:50]
    ]
    return EvidenceBundle(
        intent=ChatIntent.COLUMN_LOOKUP,
        classification=AnswerClassification.REPORTED,
        confidence=ConfidenceLevel.HIGH,
        headline=(
            f"The dataset has {len(cols)} columns: "
            + ", ".join(c.get("name", "?") for c in cols[:8])
            + ("…" if len(cols) > 8 else ".")
        ),
        evidence=evidence,
    )


def _handle_data_quality(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    profile = ctx.primary.profile
    quality = profile.get("quality") or {}
    missing = profile.get("missing") or {}
    dupes = profile.get("duplicates") or {}

    evidence: List[ChatEvidence] = []
    if quality:
        evidence.append(
            ChatEvidence(
                label="Overall quality",
                value=quality.get("overall_score"),
                display_value=(
                    f"{quality.get('overall_score', 0):.1f}/100 (grade {quality.get('grade', '?')})"
                ),
                source="profile.quality",
                status=AnswerClassification.CALCULATED,
            )
        )
    if missing.get("status") == "ok":
        evidence.append(
            ChatEvidence(
                label="Missing values",
                value=missing.get("total_missing"),
                display_value=(
                    f"{missing.get('total_missing', 0):,} cells ("
                    f"{(missing.get('missing_ratio') or 0.0) * 100:.2f}% of the data)"
                ),
                source="profile.missing",
                status=AnswerClassification.REPORTED,
            )
        )
    if dupes.get("status") == "ok":
        evidence.append(
            ChatEvidence(
                label="Duplicate rows",
                value=dupes.get("duplicate_rows"),
                display_value=(
                    f"{dupes.get('duplicate_rows', 0):,} rows ("
                    f"{(dupes.get('duplicate_ratio') or 0.0) * 100:.2f}%)"
                ),
                source="profile.duplicates",
                status=AnswerClassification.REPORTED,
            )
        )

    headline = "Data quality summary."
    if quality:
        headline = (
            f"Overall data quality is {quality.get('overall_score', 0):.1f}/100 "
            f"(grade {quality.get('grade', '?')})."
        )
    return EvidenceBundle(
        intent=ChatIntent.DATA_QUALITY,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.HIGH if evidence else ConfidenceLevel.LOW,
        headline=headline,
        evidence=evidence,
        notes=list(quality.get("notes") or []),
    )


def _handle_period_range(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    ext = ctx.primary.extraction
    start = ext.period_start if ext else None
    end = ext.period_end if ext else None
    if not start and not end:
        return _empty_bundle(
            ChatIntent.PERIOD_RANGE,
            "The dataset does not contain a recognised date column, so I "
            "can't determine its reporting period range.",
        )
    return EvidenceBundle(
        intent=ChatIntent.PERIOD_RANGE,
        classification=AnswerClassification.REPORTED,
        confidence=ConfidenceLevel.HIGH,
        headline=(
            f"The dataset covers {start or 'earliest available'} to "
            f"{end or 'latest available'}."
        ),
        evidence=[
            ChatEvidence(
                label="Earliest period",
                display_value=start,
                source="profile.date_column",
                status=AnswerClassification.REPORTED,
            ),
            ChatEvidence(
                label="Latest period",
                display_value=end,
                source="profile.date_column",
                status=AnswerClassification.REPORTED,
            ),
        ],
    )


# ---------------------------------------------------------------------------
# Handlers — metric lookup (single value)
# ---------------------------------------------------------------------------
def _handle_metric_lookup(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    slots = query.slots
    if not slots.metric_ids:
        return _empty_bundle(ChatIntent.METRIC_LOOKUP, "I couldn't identify a metric in that question.")

    metric_id = _metric_id_from_value(slots.metric_ids[0])
    if metric_id is None:
        return _empty_bundle(ChatIntent.METRIC_LOOKUP, "Unrecognised metric.")

    entity_ref = slots.entity
    entity_ctx = _entity_for(entity_ref, ctx)
    if entity_ctx is None or not entity_ctx.has_data():
        return _no_entity_data(ChatIntent.METRIC_LOOKUP, entity_ref, ctx)

    if slots.periods:
        return _metric_at_period(metric_id, entity_ref, entity_ctx, ctx, slots.periods[0])

    return _metric_aggregate(metric_id, entity_ref, entity_ctx, ctx)


def _handle_ratio_lookup(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    slots = query.slots
    metric_id = None
    for m_value in slots.metric_ids:
        mid = _metric_id_from_value(m_value)
        if mid is None:
            continue
        defn = METRIC_REGISTRY.get(mid)
        if defn and defn.is_derived:
            metric_id = mid
            break
    if metric_id is None:
        return _empty_bundle(ChatIntent.RATIO_LOOKUP, "No ratio recognised in that question.")

    entity_ctx = _entity_for(slots.entity, ctx) or ctx.primary
    match = next((r for r in entity_ctx.ratios if r.metric_id == metric_id), None)
    if match is None:
        return _missing_ratio(metric_id, entity_ctx, slots.entity, ctx)
    return _ratio_bundle(match, entity_ctx, slots.entity, ctx)


def _handle_period_comparison(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    slots = query.slots
    if not slots.metric_ids or len(slots.periods) < 1:
        return _empty_bundle(
            ChatIntent.PERIOD_COMPARISON,
            "I need a metric and at least one period (or two periods) to compare.",
        )
    metric_id = _metric_id_from_value(slots.metric_ids[0])
    if metric_id is None:
        return _empty_bundle(ChatIntent.PERIOD_COMPARISON, "Unrecognised metric.")

    entity_ref = slots.entity
    entity_ctx = _entity_for(entity_ref, ctx)
    if entity_ctx is None or not entity_ctx.has_data():
        return _no_entity_data(ChatIntent.PERIOD_COMPARISON, entity_ref, ctx)

    a = slots.periods[0]
    b = slots.periods[1] if len(slots.periods) > 1 else PeriodRef(kind="previous", label="previous period")

    a_val, a_label, a_note = _metric_by_period(metric_id, entity_ctx, a)
    b_val, b_label, b_note = _metric_by_period(metric_id, entity_ctx, b)

    unit = _def_unit(metric_id)
    entity_name = _entity_label(entity_ref, ctx)

    evidence = [
        ChatEvidence(
            label=f"{METRIC_REGISTRY[metric_id].display_name} — {a_label}",
            value=a_val,
            display_value=_format_value(a_val, unit),
            metric_id=metric_id.value,
            period=a_label,
            entity=entity_ref.value,
            entity_name=entity_name,
            unit=unit.value,
            source="metric_extractor+period_filter",
            status=(
                AnswerClassification.REPORTED
                if a_val is not None
                else AnswerClassification.UNAVAILABLE
            ),
        ),
        ChatEvidence(
            label=f"{METRIC_REGISTRY[metric_id].display_name} — {b_label}",
            value=b_val,
            display_value=_format_value(b_val, unit),
            metric_id=metric_id.value,
            period=b_label,
            entity=entity_ref.value,
            entity_name=entity_name,
            unit=unit.value,
            source="metric_extractor+period_filter",
            status=(
                AnswerClassification.REPORTED
                if b_val is not None
                else AnswerClassification.UNAVAILABLE
            ),
        ),
    ]
    notes: List[str] = [n for n in (a_note, b_note) if n]

    if a_val is None or b_val is None:
        return EvidenceBundle(
            intent=ChatIntent.PERIOD_COMPARISON,
            classification=AnswerClassification.UNAVAILABLE,
            confidence=ConfidenceLevel.LOW,
            headline=(
                f"I can't compare {METRIC_REGISTRY[metric_id].display_name} across "
                f"those periods — one or both values are unavailable in the dataset."
            ),
            evidence=evidence,
            notes=notes,
            metric_hint=metric_id.value,
            entity_hint=entity_ref,
            period_hint=a,
        )

    delta = a_val - b_val
    pct = (delta / abs(b_val) * 100.0) if b_val else None
    calc = CalculationTrace(
        formula=f"({_format_value(a_val, unit)} - {_format_value(b_val, unit)}) / |{_format_value(b_val, unit)}| × 100",
        result=pct,
        inputs={a_label: a_val, b_label: b_val},
        explanation="Change in the metric from the earlier period to the later period.",
    )
    display_pct = f"{pct:+.2f}%" if pct is not None else "not calculable"
    display_abs = _format_value(delta, unit)
    headline = (
        f"{METRIC_REGISTRY[metric_id].display_name} changed by {display_abs} "
        f"({display_pct}) between {b_label} and {a_label}."
    )
    return EvidenceBundle(
        intent=ChatIntent.PERIOD_COMPARISON,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.HIGH,
        headline=headline,
        evidence=evidence,
        calculations=[calc],
        notes=notes,
        metric_hint=metric_id.value,
        entity_hint=entity_ref,
        period_hint=a,
    )


def _handle_trend(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    slots = query.slots
    metric_id = _metric_id_from_value(slots.metric_ids[0]) if slots.metric_ids else None
    if metric_id is None:
        return _empty_bundle(ChatIntent.TREND_ANALYSIS, "Which metric's trend would you like?")

    entity_ref = slots.entity
    entity_ctx = _entity_for(entity_ref, ctx) or ctx.primary
    trend = entity_ctx.trends.get(metric_id)
    if trend is None:
        # Try to derive series from the DataFrame directly.
        derived = _derive_trend(entity_ctx, metric_id)
        if derived is None:
            return _empty_bundle(
                ChatIntent.TREND_ANALYSIS,
                (
                    f"I don't have a time series for "
                    f"{METRIC_REGISTRY[metric_id].display_name} in "
                    f"{_entity_label(entity_ref, ctx)}."
                ),
            )
        trend = derived

    unit = _def_unit(metric_id)
    entity_name = _entity_label(entity_ref, ctx)
    evidence: List[ChatEvidence] = []
    for period_label, value in list(trend.period_series.items())[:8]:
        evidence.append(
            ChatEvidence(
                label=f"{METRIC_REGISTRY[metric_id].display_name} — {period_label}",
                value=value,
                display_value=_format_value(value, unit),
                metric_id=metric_id.value,
                period=period_label,
                entity=entity_ref.value,
                entity_name=entity_name,
                unit=unit.value,
                source="trend_analyzer",
                status=AnswerClassification.REPORTED,
            )
        )

    growth_note = None
    calc: List[CalculationTrace] = []
    if trend.growth_rate is not None:
        calc.append(
            CalculationTrace(
                formula="(latest - earliest) / |earliest| × 100",
                result=trend.growth_rate,
                explanation="Total change across observed periods.",
            )
        )
        growth_note = (
            f"Total change: {trend.growth_rate:+.2f}%. Direction: "
            f"{trend.direction.replace('_', ' ')}."
        )

    headline = (
        f"{METRIC_REGISTRY[metric_id].display_name} is {trend.direction.replace('_', ' ')} "
        f"across {trend.period_count} observed periods for {entity_name}."
    )
    notes = [growth_note] if growth_note else []
    return EvidenceBundle(
        intent=ChatIntent.TREND_ANALYSIS,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.HIGH if len(evidence) >= 2 else ConfidenceLevel.MEDIUM,
        headline=headline,
        evidence=evidence,
        calculations=calc,
        notes=notes,
        metric_hint=metric_id.value,
        entity_hint=entity_ref,
    )


# ---------------------------------------------------------------------------
# Handlers — health / SWOT / recommendation
# ---------------------------------------------------------------------------
def _handle_health(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    ar = ctx.analysis_result
    if not ar or not ar.financial_health:
        return _empty_bundle(
            ChatIntent.FINANCIAL_HEALTH,
            "No financial health score has been calculated for this dataset yet.",
        )
    fh = ar.financial_health
    evidence = [
        ChatEvidence(
            label="Overall health score",
            value=fh.overall_score,
            display_value=f"{fh.overall_score:.1f}/100 (grade {fh.grade})",
            source="health_scorer",
            status=AnswerClassification.CALCULATED,
        )
    ]
    for name, value in fh.dimensions.items():
        evidence.append(
            ChatEvidence(
                label=f"Dimension: {name}",
                value=value,
                display_value=f"{value:.1f}/100",
                source="health_scorer",
                status=AnswerClassification.CALCULATED,
            )
        )
    weakest = None
    if fh.dimensions:
        weakest = min(fh.dimensions.items(), key=lambda kv: kv[1])
    headline = (
        f"Overall financial health is {fh.overall_score:.1f}/100 (grade {fh.grade}) "
        f"for {ctx.primary.display_name}."
    )
    if weakest:
        headline += f" Weakest dimension: {weakest[0]} at {weakest[1]:.1f}/100."
    return EvidenceBundle(
        intent=ChatIntent.FINANCIAL_HEALTH,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.HIGH,
        headline=headline,
        evidence=evidence,
        notes=list(fh.notes),
    )


def _handle_risks(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    ar = ctx.analysis_result
    risks = list(ar.risks) if ar and ar.risks else []
    if not risks:
        return _empty_bundle(
            ChatIntent.RISK_ANALYSIS,
            "No material data-driven risks were identified for this analysis.",
        )
    high = [r for r in risks if r.severity == Priority.HIGH]
    ordered: List[RiskItem] = high + [r for r in risks if r not in high]
    evidence = [
        ChatEvidence(
            label=r.title,
            display_value=r.description,
            source="analysis_result.risks",
            status=AnswerClassification.CALCULATED,
        )
        for r in ordered[:6]
    ]
    headline = (
        f"{len(risks)} risk(s) surfaced; "
        f"{len(high)} at high severity."
        if risks
        else "No risks identified."
    )
    return EvidenceBundle(
        intent=ChatIntent.RISK_ANALYSIS,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.HIGH,
        headline=headline,
        evidence=evidence,
    )


def _handle_strengths(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    ar = ctx.analysis_result
    strengths = list(ar.strengths) if ar else []
    if not strengths:
        return _empty_bundle(
            ChatIntent.STRENGTH_ANALYSIS,
            "No standout strengths were identified from the available data.",
        )
    evidence = [
        ChatEvidence(label=s, source="analysis_result.strengths", status=AnswerClassification.CALCULATED)
        for s in strengths[:6]
    ]
    return EvidenceBundle(
        intent=ChatIntent.STRENGTH_ANALYSIS,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.HIGH,
        headline=f"{len(strengths)} strength(s) identified from the analysis.",
        evidence=evidence,
    )


def _handle_opportunities(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    ar = ctx.analysis_result
    items = list(ar.opportunities) if ar else []
    if not items:
        return _empty_bundle(
            ChatIntent.OPPORTUNITY_ANALYSIS,
            "No opportunities were highlighted from the available data.",
        )
    return EvidenceBundle(
        intent=ChatIntent.OPPORTUNITY_ANALYSIS,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.HIGH,
        headline=f"{len(items)} opportunit(y|ies) identified.".replace("|", "y"),
        evidence=[
            ChatEvidence(label=o, source="analysis_result.opportunities", status=AnswerClassification.CALCULATED)
            for o in items[:6]
        ],
    )


def _handle_weaknesses(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    ar = ctx.analysis_result
    items = list(ar.weaknesses) if ar else []
    if not items:
        return _empty_bundle(
            ChatIntent.WEAKNESS_ANALYSIS,
            "No specific weaknesses were flagged from the available data.",
        )
    return EvidenceBundle(
        intent=ChatIntent.WEAKNESS_ANALYSIS,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.HIGH,
        headline=f"{len(items)} weakness(es) flagged.",
        evidence=[
            ChatEvidence(label=w, source="analysis_result.weaknesses", status=AnswerClassification.CALCULATED)
            for w in items[:6]
        ],
    )


def _handle_recommendations(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    ar = ctx.analysis_result
    recs = list(ar.recommendations) if ar and ar.recommendations else []
    if not recs:
        return _empty_bundle(
            ChatIntent.RECOMMENDATION,
            "No data-supported recommendations were generated for this analysis.",
        )
    evidence = [
        ChatEvidence(
            label=r.text,
            source="analysis_result.recommendations",
            status=AnswerClassification.CALCULATED,
        )
        for r in recs[:6]
    ]
    return EvidenceBundle(
        intent=ChatIntent.RECOMMENDATION,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.HIGH,
        headline=(
            f"{len(recs)} recommendation(s) from the analysis. "
            "These are suggested areas to investigate, not guaranteed outcomes."
        ),
        evidence=evidence,
    )


def _handle_explanation(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    """"Why is X low?" — surface health notes + insights that mention the metric."""
    ar = ctx.analysis_result
    if not ar:
        return _empty_bundle(ChatIntent.EXPLANATION, "No analysis result is available yet.")
    notes = list(ar.warnings)
    if ar.financial_health:
        notes.extend(ar.financial_health.notes)
    related_texts: List[str] = []
    for i in ar.insights + ar.recommendations:
        if any(mid in query.slots.metric_ids for mid in i.related_metrics):
            related_texts.append(i.text)
    if not notes and not related_texts:
        return _empty_bundle(
            ChatIntent.EXPLANATION,
            "The analysis result doesn't include enough evidence to explain that "
            "without speculating.",
        )
    evidence = [
        ChatEvidence(label=t, source="analysis_result.insights", status=AnswerClassification.CALCULATED)
        for t in related_texts[:6]
    ]
    return EvidenceBundle(
        intent=ChatIntent.EXPLANATION,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.MEDIUM,
        headline=(
            "Here's what the analysis surfaces about that. "
            "Any relationships are described but not claimed as causation."
        ),
        evidence=evidence,
        notes=notes[:6] + ["The dataset shows relationships; it does not by itself establish causation."],
    )


# ---------------------------------------------------------------------------
# Handlers — merger
# ---------------------------------------------------------------------------
def _handle_merger_overview(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    if ctx.analysis_mode != AnalysisMode.MERGER_PARTNERSHIP_ANALYSIS or not ctx.analysis_result:
        return _mode_mismatch(ChatIntent.MERGER_OVERVIEW, "merger analysis")
    ar = ctx.analysis_result
    scenario = ar.combined_scenario
    da = ctx.domain_analysis or {}
    m_rec = da.get("merger_recommendation") or {}
    dom_rows = da.get("comparison_rows") or []

    if (not scenario or not scenario.metrics) and not dom_rows:
        return _empty_bundle(
            ChatIntent.MERGER_OVERVIEW,
            "The combined scenario contains no metrics — verify both datasets have overlapping fields.",
        )
    evidence: List[ChatEvidence] = []
    if m_rec.get("recommendation"):
        evidence.append(
            ChatEvidence(
                label=f"Merger Recommendation ({da.get('domain_display_name', 'Domain')})",
                display_value=f"{m_rec['recommendation']} (confidence: {m_rec.get('confidence', 'medium')})",
                source="domain_intelligence.merger_recommendation",
                status=AnswerClassification.CALCULATED,
            )
        )
    for r in dom_rows:
        if r.get("category") == "domain_kpi" and (r.get("primary_value") is not None or r.get("secondary_value") is not None):
            pa = f"{r['primary_value']:,.2f}" if r.get("primary_value") is not None else "—"
            pb = f"{r['secondary_value']:,.2f}" if r.get("secondary_value") is not None else "—"
            evidence.append(
                ChatEvidence(
                    label=f"{r['display_name']} (A vs B)",
                    display_value=f"{ctx.primary.display_name}: {pa} | {ctx.secondary.display_name if ctx.secondary else 'Company B'}: {pb}",
                    source="domain_intelligence.comparison_rows",
                    status=AnswerClassification.CALCULATED,
                )
            )
            if len(evidence) >= 5:
                break
    for m in (scenario.metrics if scenario else [])[:6]:
        evidence.append(
            ChatEvidence(
                label=m.display_name,
                value=m.value,
                display_value=_format_value(m.value, m.unit),
                metric_id=m.metric_id.value,
                unit=m.unit.value,
                entity=EntityRef.COMBINED.value,
                entity_name="Combined scenario",
                source="merger_analyzer.combined_scenario",
                status=AnswerClassification.SCENARIO,
            )
        )
    headline = (
        f"[{da.get('domain_display_name', 'Financial')}] {m_rec.get('recommendation', 'Merger Overview')}: "
        f"{m_rec.get('rationale', '')}"
        if m_rec.get("recommendation")
        else (
            f"Hypothetical combined scenario for "
            f"{ctx.primary.display_name} + "
            f"{ctx.secondary.display_name if ctx.secondary else 'the other company'}. "
            "Not a forecast."
        )
    )
    notes = list(scenario.caveats if scenario else [])
    for qa in (da.get("key_questions_answered") or [])[:3]:
        notes.append(f"{qa['question']} → {qa['answer']}")
    return EvidenceBundle(
        intent=ChatIntent.MERGER_OVERVIEW,
        classification=AnswerClassification.SCENARIO,
        confidence=ConfidenceLevel.MEDIUM,
        headline=headline,
        evidence=evidence,
        notes=notes,
        entity_hint=EntityRef.COMBINED,
    )


def _handle_merger_metric(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    if ctx.analysis_mode != AnalysisMode.MERGER_PARTNERSHIP_ANALYSIS or not ctx.analysis_result:
        return _mode_mismatch(ChatIntent.MERGER_METRIC, "merger analysis")
    slots = query.slots
    ar = ctx.analysis_result
    da = ctx.domain_analysis or {}
    q_text = query.normalized_text.lower()
    comp_rows = da.get("comparison_rows") or []

    def _matching_domain_rows() -> List[Dict[str, Any]]:
        return [
            r for r in comp_rows
            if r.get("display_name") and any(
                tok in q_text for tok in str(r["display_name"]).lower().split() if len(tok) > 3
            )
        ]

    if not slots.metric_ids:
        dom_matches = _matching_domain_rows()
        if dom_matches:
            b_name = ctx.secondary.display_name if ctx.secondary else "Company B"
            evidence = []
            for r in dom_matches[:4]:
                pa = r.get("primary_value") if r.get("primary_value") is not None else r.get("company_a_value")
                pb = r.get("secondary_value") if r.get("secondary_value") is not None else r.get("company_b_value")
                va = r.get("primary_display") or (f"{pa:,.2f}" if pa is not None else "—")
                vb = r.get("secondary_display") or (f"{pb:,.2f}" if pb is not None else "—")
                vc = r.get("combined_display") or (f"{r['combined_value']:,.2f}" if r.get("combined_value") is not None else "—")
                evidence.append(
                    ChatEvidence(
                        label=f"{r['display_name']} [{da.get('domain_display_name', 'Domain')}]",
                        value=r.get("combined_value"),
                        display_value=f"{ctx.primary.display_name}: {va} | {b_name}: {vb} | Combined: {vc}",
                        entity=EntityRef.COMBINED.value,
                        source="domain_intelligence.merger",
                        status=AnswerClassification.SCENARIO,
                    )
                )
            return EvidenceBundle(
                intent=ChatIntent.MERGER_METRIC,
                classification=AnswerClassification.SCENARIO,
                confidence=ConfidenceLevel.MEDIUM,
                headline=(
                    f"{dom_matches[0]['display_name']} across {ctx.primary.display_name}, "
                    f"{b_name}, and combined {da.get('domain_display_name', '')} scenario."
                ),
                evidence=evidence,
                notes=[
                    "Domain-specific combined figures sum additive bases and recalculate ratios under SCENARIO provenance.",
                ],
            )
        return _handle_merger_overview(query, ctx)
    metric_id = _metric_id_from_value(slots.metric_ids[0])
    if metric_id is None:
        return _empty_bundle(ChatIntent.MERGER_METRIC, "Unrecognised metric.")
    scenario_metric = _find(ar.combined_scenario.metrics if ar.combined_scenario else [], metric_id)
    a_metric = _find(ar.primary_entity.metrics if ar.primary_entity else [], metric_id)
    b_metric = _find(ar.secondary_entity.metrics if ar.secondary_entity else [], metric_id)

    evidence: List[ChatEvidence] = []
    for label, m, entity_ref, entity_name in (
        (ctx.primary.display_name, a_metric, EntityRef.PRIMARY, ctx.primary.display_name),
        (
            ctx.secondary.display_name if ctx.secondary else "Other",
            b_metric,
            EntityRef.SECONDARY,
            ctx.secondary.display_name if ctx.secondary else "Other",
        ),
        ("Combined scenario", scenario_metric, EntityRef.COMBINED, "Combined scenario"),
    ):
        if m is None or m.value is None:
            continue
        evidence.append(
            ChatEvidence(
                label=f"{m.display_name} — {label}",
                value=m.value,
                display_value=_format_value(m.value, m.unit),
                metric_id=m.metric_id.value,
                unit=m.unit.value,
                entity=entity_ref.value,
                entity_name=entity_name,
                source="merger_analyzer",
                status=_classification_for_status(m.status),
            )
        )

    if not evidence:
        dom_matches = _matching_domain_rows()
        if dom_matches:
            b_name = ctx.secondary.display_name if ctx.secondary else "Company B"
            for r in dom_matches[:3]:
                pa = r.get("primary_value") if r.get("primary_value") is not None else r.get("company_a_value")
                pb = r.get("secondary_value") if r.get("secondary_value") is not None else r.get("company_b_value")
                va = r.get("primary_display") or (f"{pa:,.2f}" if pa is not None else "—")
                vb = r.get("secondary_display") or (f"{pb:,.2f}" if pb is not None else "—")
                vc = r.get("combined_display") or (f"{r['combined_value']:,.2f}" if r.get("combined_value") is not None else "—")
                evidence.append(
                    ChatEvidence(
                        label=f"{r['display_name']} [{da.get('domain_display_name', 'Domain')}]",
                        value=r.get("combined_value"),
                        display_value=f"{ctx.primary.display_name}: {va} | {b_name}: {vb} | Combined: {vc}",
                        entity=EntityRef.COMBINED.value,
                        source="domain_intelligence.merger",
                        status=AnswerClassification.SCENARIO,
                    )
                )
            return EvidenceBundle(
                intent=ChatIntent.MERGER_METRIC,
                classification=AnswerClassification.SCENARIO,
                confidence=ConfidenceLevel.MEDIUM,
                headline=f"{dom_matches[0]['display_name']} comparison across the two companies.",
                evidence=evidence,
                notes=[
                    "Domain-specific combined figures sum additive bases and recalculate ratios under SCENARIO provenance.",
                ],
            )
        return _empty_bundle(
            ChatIntent.MERGER_METRIC,
            f"{METRIC_REGISTRY[metric_id].display_name} isn't available in either dataset.",
        )

    headline = (
        f"{METRIC_REGISTRY[metric_id].display_name} across the merger scenario "
        "(primary + secondary + combined)."
    )
    return EvidenceBundle(
        intent=ChatIntent.MERGER_METRIC,
        classification=AnswerClassification.SCENARIO,
        confidence=ConfidenceLevel.HIGH if len(evidence) == 3 else ConfidenceLevel.MEDIUM,
        headline=headline,
        evidence=evidence,
        notes=[
            "Combined values are arithmetic sums of standalone figures — not adjusted for overlap.",
        ],
        metric_hint=metric_id.value,
    )


def _handle_merger_synergies(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    if ctx.analysis_mode != AnalysisMode.MERGER_PARTNERSHIP_ANALYSIS or not ctx.analysis_result:
        return _mode_mismatch(ChatIntent.MERGER_SYNERGY, "merger analysis")
    synergies: List[SynergyItem] = list(ctx.analysis_result.synergies)
    if not synergies:
        return _empty_bundle(
            ChatIntent.MERGER_SYNERGY,
            "No data-supported synergies were identified from the two datasets.",
        )
    evidence = [
        ChatEvidence(
            label=s.title,
            display_value=s.description,
            source="merger_analyzer.synergies",
            status=AnswerClassification.SCENARIO,
        )
        for s in synergies[:6]
    ]
    return EvidenceBundle(
        intent=ChatIntent.MERGER_SYNERGY,
        classification=AnswerClassification.SCENARIO,
        confidence=ConfidenceLevel.MEDIUM,
        headline=f"{len(synergies)} potential synergy area(s) surfaced from the data.",
        evidence=evidence,
        notes=["Synergy magnitudes cannot be quantified from standalone datasets alone."],
    )


def _handle_merger_risks(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    if ctx.analysis_mode != AnalysisMode.MERGER_PARTNERSHIP_ANALYSIS or not ctx.analysis_result:
        return _mode_mismatch(ChatIntent.MERGER_RISK, "merger analysis")
    return _handle_risks(query, ctx)


def _handle_merger_compatibility(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    if ctx.analysis_mode != AnalysisMode.MERGER_PARTNERSHIP_ANALYSIS or not ctx.analysis_result:
        return _mode_mismatch(ChatIntent.MERGER_COMPATIBILITY, "merger analysis")
    ar = ctx.analysis_result
    a_metrics = set(m.metric_id for m in (ar.primary_entity.metrics if ar.primary_entity else []) if m.value is not None)
    b_metrics = set(m.metric_id for m in (ar.secondary_entity.metrics if ar.secondary_entity else []) if m.value is not None)
    overlap = a_metrics & b_metrics
    only_a = a_metrics - b_metrics
    only_b = b_metrics - a_metrics
    evidence = [
        ChatEvidence(
            label="Overlapping metrics",
            value=float(len(overlap)),
            display_value=f"{len(overlap)} metric(s)",
            source="merger_analyzer",
            status=AnswerClassification.REPORTED,
        ),
        ChatEvidence(
            label="Only in primary",
            value=float(len(only_a)),
            display_value=f"{len(only_a)} metric(s)",
            source="merger_analyzer",
            status=AnswerClassification.REPORTED,
        ),
        ChatEvidence(
            label="Only in secondary",
            value=float(len(only_b)),
            display_value=f"{len(only_b)} metric(s)",
            source="merger_analyzer",
            status=AnswerClassification.REPORTED,
        ),
    ]
    if ar.confidence:
        evidence.append(
            ChatEvidence(
                label="Metric coverage confidence",
                value=ar.confidence.metric_coverage,
                display_value=f"{ar.confidence.metric_coverage * 100:.1f}%",
                source="merger_analyzer.confidence",
                status=AnswerClassification.CALCULATED,
            )
        )
    return EvidenceBundle(
        intent=ChatIntent.MERGER_COMPATIBILITY,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.MEDIUM,
        headline=(
            f"Metric compatibility between the two datasets: {len(overlap)} shared "
            f"metric(s); {len(only_a)} only in the primary, {len(only_b)} only in the secondary."
        ),
        evidence=evidence,
        notes=list(ar.warnings),
    )


# ---------------------------------------------------------------------------
# Handlers — benchmark
# ---------------------------------------------------------------------------
def _handle_competitor_comparison(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    if ctx.analysis_mode != AnalysisMode.COMPETITOR_MARKET_BENCHMARK or not ctx.analysis_result:
        return _mode_mismatch(ChatIntent.COMPETITOR_COMPARISON, "competitor benchmark analysis")
    ar = ctx.analysis_result
    da = ctx.domain_analysis or {}
    dom_rows = da.get("domain_comparisons") or []
    metric_id = _metric_id_from_value(query.slots.metric_ids[0]) if query.slots.metric_ids else None
    rows: List[ComparisonRow] = list(ar.comparisons)
    if metric_id:
        rows = [r for r in rows if r.metric_id == metric_id]
    if not rows and not dom_rows:
        return _empty_bundle(
            ChatIntent.COMPETITOR_COMPARISON,
            "No comparable metrics were found between the primary and competitor datasets.",
        )

    all_metric_evidence: List[ChatEvidence] = []
    if rows:
        focus = rows[0]
        evidence = _comparison_evidence(focus, ctx, include_market=False)
        for r in rows[:4]:
            all_metric_evidence.extend(_comparison_evidence(r, ctx, include_market=False))
        headline = _comparison_headline(focus, ctx)
        metric_hint = focus.metric_id.value
    else:
        evidence = []
        headline = f"{da.get('domain_display_name', 'Domain')} Competitor Comparison"
        metric_hint = None

    # Append domain-specific KPI comparison rows
    q_text = query.normalized_text.lower()
    dom_kpis = [r for r in dom_rows if r.get("category") == "domain_kpi"]
    # Prioritize matching KPI if user asked about e.g. construction cost / cost per sqft
    matching_kpis = [
        r for r in dom_kpis
        if any(tok in q_text for tok in r["display_name"].lower().split() if len(tok) > 3)
    ]
    ordered_dom_kpis = matching_kpis + [r for r in dom_kpis if r not in matching_kpis]
    for r in ordered_dom_kpis[:4]:
        va = f"{r['primary_value']:,.2f}" if r.get("primary_value") is not None else "—"
        vb = f"{r['competitor_value']:,.2f}" if r.get("competitor_value") is not None else "—"
        gap = f" ({r['percentage_gap']:+.1f}%, {r['status']})" if r.get("percentage_gap") is not None else ""
        all_metric_evidence.append(
            ChatEvidence(
                label=f"{r['display_name']} [{da.get('domain_display_name', 'Domain')}]",
                value=r.get("primary_value"),
                display_value=f"You: {va} vs {ctx.secondary.display_name if ctx.secondary else 'Competitor'}: {vb}{gap}",
                source="domain_intelligence.benchmark",
                status=AnswerClassification.CALCULATED,
            )
        )
    if matching_kpis and not metric_id:
        top_match = matching_kpis[0]
        va = f"{top_match['primary_value']:,.2f}" if top_match.get("primary_value") is not None else "—"
        vb = f"{top_match['competitor_value']:,.2f}" if top_match.get("competitor_value") is not None else "—"
        headline = (
            f"{top_match['display_name']}: {ctx.primary.display_name} {va} vs "
            f"{ctx.secondary.display_name if ctx.secondary else 'Competitor'} {vb} ({top_match.get('status', 'na')})."
        )

    notes = [da.get("scope_disclaimer") or "Only the competitor dataset you uploaded informs this comparison."]
    return EvidenceBundle(
        intent=ChatIntent.COMPETITOR_COMPARISON,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.HIGH,
        headline=headline,
        evidence=all_metric_evidence if not metric_id else evidence,
        notes=notes,
        metric_hint=metric_hint,
        entity_hint=EntityRef.SECONDARY,
    )


def _handle_market_benchmark(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    if ctx.analysis_mode != AnalysisMode.COMPETITOR_MARKET_BENCHMARK or not ctx.analysis_result:
        return _mode_mismatch(ChatIntent.MARKET_BENCHMARK, "competitor benchmark analysis")
    ar = ctx.analysis_result
    if ar.market_entity is None:
        return _empty_bundle(
            ChatIntent.MARKET_BENCHMARK,
            "No market benchmark dataset was uploaded for this analysis.",
        )
    metric_id = _metric_id_from_value(query.slots.metric_ids[0]) if query.slots.metric_ids else None
    rows: List[ComparisonRow] = [r for r in ar.comparisons if r.market_value is not None]
    if metric_id:
        rows = [r for r in rows if r.metric_id == metric_id]
    if not rows:
        return _empty_bundle(
            ChatIntent.MARKET_BENCHMARK,
            "The market dataset does not share the requested metric with the primary dataset.",
        )
    evidence: List[ChatEvidence] = []
    for r in rows[:6]:
        evidence.extend(_comparison_evidence(r, ctx, include_market=True))
    focus = rows[0]
    return EvidenceBundle(
        intent=ChatIntent.MARKET_BENCHMARK,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.MEDIUM,
        headline=_comparison_headline(focus, ctx, include_market=True),
        evidence=evidence,
        notes=[
            "Market values come from the market dataset you uploaded — no other market data is used.",
        ],
        metric_hint=focus.metric_id.value,
        entity_hint=EntityRef.MARKET,
    )


def _handle_gaps(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    if ctx.analysis_mode != AnalysisMode.COMPETITOR_MARKET_BENCHMARK or not ctx.analysis_result:
        return _mode_mismatch(ChatIntent.GAP_ANALYSIS, "competitor benchmark analysis")
    ar = ctx.analysis_result
    da = ctx.domain_analysis or {}
    dom_gaps = da.get("domain_gaps") or []
    gaps = list(ar.gaps)
    if not gaps and not dom_gaps:
        return _empty_bundle(
            ChatIntent.GAP_ANALYSIS,
            "No behind-benchmark gaps were identified — the primary company is at "
            "or ahead of parity on the comparable metrics.",
        )
    evidence: List[ChatEvidence] = []
    seen_labels = set()
    for dg in dom_gaps[:5]:
        if dg.get("category") == "domain_kpi":
            lbl = f"{dg['display_name']} ({dg['priority']} priority)"
            seen_labels.add(dg["display_name"].lower())
            cur_v = f"{dg['current_value']:,.2f}" if dg.get("current_value") is not None else "—"
            bm_v = f"{dg['benchmark_value']:,.2f}" if dg.get("benchmark_value") is not None else "—"
            pct_v = f", gap: {dg['percentage_gap']:+.2f}%" if dg.get("percentage_gap") is not None else ""
            evidence.append(
                ChatEvidence(
                    label=lbl,
                    value=dg.get("percentage_gap"),
                    display_value=f"You: {cur_v}, benchmark: {bm_v}{pct_v}",
                    entity=EntityRef.PRIMARY.value,
                    source="domain_intelligence.gaps",
                    status=AnswerClassification.CALCULATED,
                )
            )
    for g in gaps[:6]:
        if g.display_name.lower() in seen_labels:
            continue
        unit = g.unit
        evidence.append(
            ChatEvidence(
                label=f"{g.display_name} ({g.priority.value} priority)",
                value=g.percentage_gap,
                display_value=(
                    f"You: {_format_value(g.current_value, unit)}, "
                    f"benchmark: {_format_value(g.benchmark_value, unit)}"
                    + (f", gap: {g.percentage_gap:+.2f}%" if g.percentage_gap is not None else "")
                ),
                metric_id=g.metric_id.value,
                unit=unit.value,
                entity=EntityRef.PRIMARY.value,
                source="benchmark_analyzer.gaps",
                status=AnswerClassification.CALCULATED,
            )
        )
    total_gaps = max(len(gaps), len(dom_gaps))
    high_count = sum(1 for g in gaps if g.priority == Priority.HIGH)
    headline = (
        f"{total_gaps} behind-benchmark gap(s) in {da.get('domain_display_name', 'Financial')} analysis; "
        f"{high_count} at high priority."
    )
    return EvidenceBundle(
        intent=ChatIntent.GAP_ANALYSIS,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.HIGH,
        headline=headline,
        evidence=evidence[:8],
        notes=[da["scope_disclaimer"]] if da.get("scope_disclaimer") else [],
    )


def _handle_roadmap(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    if ctx.analysis_mode != AnalysisMode.COMPETITOR_MARKET_BENCHMARK or not ctx.analysis_result:
        return _mode_mismatch(ChatIntent.ROADMAP, "competitor benchmark analysis")
    ar = ctx.analysis_result
    da = ctx.domain_analysis or {}
    action_plan = da.get("action_plan") or {}
    gaps = [g for g in ar.gaps if g.near_term_target is not None]
    if not gaps and not any(action_plan.values()):
        return _empty_bundle(
            ChatIntent.ROADMAP,
            "There are no behind-benchmark gaps to build a roadmap from.",
        )
    evidence: List[ChatEvidence] = []
    for tier_key, tier_lbl in (("high_priority", "HIGH"), ("medium_priority", "MEDIUM"), ("long_term_strategic", "LONG-TERM")):
        for item in action_plan.get(tier_key, [])[:3]:
            evidence.append(
                ChatEvidence(
                    label=f"[{tier_lbl}] {item['linked_gap_metric']}",
                    display_value=item["action"],
                    source="domain_intelligence.action_plan",
                    status=AnswerClassification.CALCULATED,
                )
            )
    for g in gaps[:4]:
        unit = g.unit
        near_target = _format_value(g.near_term_target, unit)
        long_target = _format_value(g.long_term_target, unit)
        evidence.append(
            ChatEvidence(
                label=g.display_name,
                display_value=(
                    f"Current {_format_value(g.current_value, unit)} → "
                    f"near-term {near_target} → long-term {long_target} "
                    f"(priority {g.priority.value})"
                ),
                metric_id=g.metric_id.value,
                unit=unit.value,
                source="benchmark_analyzer.gaps",
                status=AnswerClassification.CALCULATED,
            )
        )
    return EvidenceBundle(
        intent=ChatIntent.ROADMAP,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.MEDIUM,
        headline=(
            f"Gap-linked strategic action plan for {da.get('domain_display_name', 'your business')}. "
            "Targets are analytical suggestions derived from uploaded competitor benchmarks."
        ),
        evidence=evidence[:8],
    )


# ---------------------------------------------------------------------------
# Handlers — fallback
# ---------------------------------------------------------------------------
def _handle_unsupported(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    return EvidenceBundle(
        intent=ChatIntent.UNSUPPORTED,
        classification=AnswerClassification.UNAVAILABLE,
        confidence=ConfidenceLevel.NONE,
        headline=(
            "I couldn't map that to a metric, period, or analysis result "
            "in your dataset. Try asking about a specific metric, a period, "
            "the health score, risks, gaps, or trends."
        ),
    )


# ---------------------------------------------------------------------------
# Metric-value helpers
# ---------------------------------------------------------------------------
def _metric_aggregate(
    metric_id: MetricId,
    entity_ref: EntityRef,
    entity_ctx: EntityContext,
    ctx: ChatContext,
) -> EvidenceBundle:
    ext = entity_ctx.extraction
    if ext is None:
        return _no_entity_data(ChatIntent.METRIC_LOOKUP, entity_ref, ctx)

    labeled = _find(ext.metrics, metric_id)
    if labeled is None or labeled.value is None or labeled.status == MetricStatus.UNAVAILABLE:
        return _missing_metric(metric_id, entity_ref, entity_ctx, ctx)

    unit = labeled.unit
    entity_name = _entity_label(entity_ref, ctx)
    evidence = [
        ChatEvidence(
            label=f"{labeled.display_name} ({entity_name})",
            value=labeled.value,
            display_value=_format_value(labeled.value, unit),
            metric_id=metric_id.value,
            entity=entity_ref.value,
            entity_name=entity_name,
            unit=unit.value,
            source="metric_extractor",
            status=_classification_for_status(labeled.status),
            period=_period_label_for(entity_ctx),
        )
    ]
    period_note = _period_label_for(entity_ctx)
    period_ref = PeriodRef(kind="raw", label=period_note or "aggregate", raw=period_note)
    return EvidenceBundle(
        intent=ChatIntent.METRIC_LOOKUP,
        classification=_classification_for_status(labeled.status),
        confidence=ConfidenceLevel.HIGH if labeled.status == MetricStatus.REPORTED else ConfidenceLevel.MEDIUM,
        headline=(
            f"{labeled.display_name} for {entity_name} is "
            f"{_format_value(labeled.value, unit)}"
            + (f" ({period_note})" if period_note else "") + "."
        ),
        evidence=evidence,
        notes=list(labeled.notes),
        metric_hint=metric_id.value,
        entity_hint=entity_ref,
        period_hint=period_ref,
    )


def _period_label_for(entity_ctx: EntityContext) -> Optional[str]:
    ext = entity_ctx.extraction
    if not ext:
        return None
    if ext.period_start and ext.period_end:
        return f"{ext.period_start[:10]} to {ext.period_end[:10]}"
    if ext.period_end:
        return ext.period_end[:10]
    return None


def _metric_at_period(
    metric_id: MetricId,
    entity_ref: EntityRef,
    entity_ctx: EntityContext,
    ctx: ChatContext,
    period: PeriodRef,
) -> EvidenceBundle:
    value, label, note = _metric_by_period(metric_id, entity_ctx, period)
    unit = _def_unit(metric_id)
    entity_name = _entity_label(entity_ref, ctx)

    if value is None:
        return EvidenceBundle(
            intent=ChatIntent.METRIC_LOOKUP,
            classification=AnswerClassification.UNAVAILABLE,
            confidence=ConfidenceLevel.LOW,
            headline=(
                f"{METRIC_REGISTRY[metric_id].display_name} for {entity_name} in "
                f"{label} is unavailable in this dataset."
            ),
            notes=[note] if note else [],
            metric_hint=metric_id.value,
            entity_hint=entity_ref,
            period_hint=period,
        )
    evidence = [
        ChatEvidence(
            label=f"{METRIC_REGISTRY[metric_id].display_name} — {label}",
            value=value,
            display_value=_format_value(value, unit),
            metric_id=metric_id.value,
            period=label,
            entity=entity_ref.value,
            entity_name=entity_name,
            unit=unit.value,
            source="metric_extractor+period_filter",
            status=AnswerClassification.REPORTED,
        )
    ]
    return EvidenceBundle(
        intent=ChatIntent.METRIC_LOOKUP,
        classification=AnswerClassification.REPORTED,
        confidence=ConfidenceLevel.HIGH,
        headline=(
            f"{METRIC_REGISTRY[metric_id].display_name} for {entity_name} in "
            f"{label}: {_format_value(value, unit)}."
        ),
        evidence=evidence,
        notes=[note] if note else [],
        metric_hint=metric_id.value,
        entity_hint=entity_ref,
        period_hint=period,
    )


def _metric_by_period(
    metric_id: MetricId,
    entity_ctx: EntityContext,
    period: PeriodRef,
) -> Tuple[Optional[float], str, Optional[str]]:
    """Compute value of ``metric_id`` for ``period`` using the DataFrame.

    Returns (value, label, note).
    """
    ext = entity_ctx.extraction
    if ext is None:
        return None, period.label, "No extraction available."

    labeled = _find(ext.metrics, metric_id)
    if labeled is None:
        return None, period.label, (
            f"{METRIC_REGISTRY[metric_id].display_name} is not present in this dataset."
        )
    column = labeled.source_columns[0] if labeled.source_columns else None

    df = entity_ctx.df
    date_col = entity_ctx.date_column

    # If we have no time series, we can only serve "latest" as the aggregate.
    if df is None or df.empty or not column or not date_col or column not in df.columns:
        # Special case: period is "latest" or matches the whole aggregate.
        if period.kind in ("latest", "raw"):
            return labeled.value, period.label, "Aggregate value; per-period breakdown unavailable."
        return None, period.label, (
            "Per-period breakdown is unavailable — the dataset has no time series."
        )

    try:
        dates = safe_to_datetime(df[date_col], date_col, df)
    except Exception:  # noqa: BLE001
        return None, period.label, "Date column could not be parsed."

    values = pd.to_numeric(df[column], errors="coerce")
    frame = pd.concat([dates, values], axis=1).dropna()
    if frame.empty:
        return None, period.label, "No usable rows for that column."
    frame.columns = ["_date", "_value"]
    frame = frame.sort_values("_date")

    if period.kind == "year":
        year = period.year
        subset = frame[frame["_date"].dt.year == year]
        if subset.empty:
            return None, f"FY{year}", (
                f"No data for FY{year}. Available years: "
                f"{sorted(frame['_date'].dt.year.unique().tolist())}."
            )
        agg = _aggregate_value(metric_id, subset["_value"])
        return agg, f"FY{year}", None

    if period.kind == "quarter":
        year = period.year
        q = period.quarter
        subset = frame[frame["_date"].dt.quarter == q]
        if year is not None:
            subset = subset[subset["_date"].dt.year == year]
        if subset.empty:
            return None, period.label, "No data for that quarter."
        agg = _aggregate_value(metric_id, subset["_value"])
        return agg, period.label, None

    if period.kind == "range":
        start = period.start_year
        end = period.end_year
        subset = frame[
            (frame["_date"].dt.year >= start) & (frame["_date"].dt.year <= end)
        ]
        if subset.empty:
            return None, period.label, "No data in that range."
        agg = _aggregate_value(metric_id, subset["_value"])
        return agg, f"{start}-{end}", None

    if period.kind == "latest":
        last_year = int(frame["_date"].dt.year.max())
        subset = frame[frame["_date"].dt.year == last_year]
        agg = _aggregate_value(metric_id, subset["_value"])
        return agg, f"FY{last_year} (latest)", None

    if period.kind == "previous":
        years = sorted(frame["_date"].dt.year.unique().tolist())
        if len(years) < 2:
            return None, period.label, "Only one year is present in the data."
        prev_year = int(years[-2])
        subset = frame[frame["_date"].dt.year == prev_year]
        agg = _aggregate_value(metric_id, subset["_value"])
        return agg, f"FY{prev_year} (previous)", None

    return None, period.label, "Period kind not supported."


# Which metrics should be summed vs pointed at latest value.
_STOCK_METRICS = {
    MetricId.ASSETS, MetricId.CURRENT_ASSETS, MetricId.NON_CURRENT_ASSETS,
    MetricId.LIABILITIES, MetricId.CURRENT_LIABILITIES, MetricId.EQUITY,
    MetricId.DEBT, MetricId.CASH, MetricId.INVENTORY, MetricId.RECEIVABLES,
    MetricId.WORKING_CAPITAL, MetricId.DEPOSITS, MetricId.CASA,
    MetricId.LOANS, MetricId.GROSS_NPA, MetricId.NET_NPA,
    MetricId.CUSTOMERS, MetricId.EMPLOYEES,
}


def _aggregate_value(metric_id: MetricId, series: pd.Series) -> Optional[float]:
    if series.empty:
        return None
    try:
        if _def_unit(metric_id) == MetricUnit.PERCENT:
            return float(series.mean())
        if metric_id in _STOCK_METRICS:
            # For balance-sheet stocks aggregated over multiple rows in a
            # period, the "latest by index" (already sorted by date) is the
            # least-wrong choice.
            return float(series.iloc[-1])
        return float(series.sum())
    except Exception:  # noqa: BLE001
        return None


def _derive_trend(entity_ctx: EntityContext, metric_id: MetricId) -> Optional[TrendResult]:
    """Compute a trend on the fly if the pre-computed map didn't have it."""
    ext = entity_ctx.extraction
    if ext is None or entity_ctx.df is None or not entity_ctx.date_column:
        return None
    labeled = _find(ext.metrics, metric_id)
    if labeled is None or not labeled.source_columns:
        return None
    column = labeled.source_columns[0]
    if column not in entity_ctx.df.columns:
        return None
    try:
        dates = safe_to_datetime(entity_ctx.df[entity_ctx.date_column], entity_ctx.date_column, entity_ctx.df)
    except Exception:  # noqa: BLE001
        return None
    values = pd.to_numeric(entity_ctx.df[column], errors="coerce")
    frame = pd.concat([dates, values], axis=1).dropna()
    frame.columns = ["_date", "_value"]
    frame = frame.sort_values("_date")
    if len(frame) < 2:
        return None

    first = float(frame["_value"].iloc[0])
    last = float(frame["_value"].iloc[-1])
    growth = None if first == 0 else (last - first) / abs(first) * 100.0
    direction = "insufficient_data"
    if growth is not None:
        direction = (
            "improving" if growth > 2.5 else "declining" if growth < -2.5 else "stable"
        )
    period_series: Dict[str, float] = {}
    for ts, value in zip(frame["_date"], frame["_value"]):
        try:
            key = pd.Timestamp(ts).strftime("%Y-%m-%d")
        except Exception:  # noqa: BLE001
            key = str(ts)
        period_series[key] = float(value)

    return TrendResult(
        metric_id=metric_id,
        column=column,
        growth_rate=growth,
        avg_period_growth=None,
        direction=direction,
        period_series=period_series,
        period_count=len(period_series),
    )


# ---------------------------------------------------------------------------
# Ratio helpers
# ---------------------------------------------------------------------------
def _ratio_bundle(
    ratio: LabeledMetric,
    entity_ctx: EntityContext,
    entity_ref: EntityRef,
    ctx: ChatContext,
) -> EvidenceBundle:
    entity_name = _entity_label(entity_ref, ctx)
    unit = ratio.unit
    evidence = [
        ChatEvidence(
            label=f"{ratio.display_name} ({entity_name})",
            value=ratio.value,
            display_value=_format_value(ratio.value, unit),
            metric_id=ratio.metric_id.value,
            entity=entity_ref.value,
            entity_name=entity_name,
            unit=unit.value,
            source="ratio_engine",
            status=_classification_for_status(ratio.status),
        )
    ]
    calc: List[CalculationTrace] = []
    if ratio.notes:
        calc.append(
            CalculationTrace(
                formula=ratio.notes[0],
                result=ratio.value,
                explanation="Derived from the labeled base metrics.",
            )
        )
    return EvidenceBundle(
        intent=ChatIntent.RATIO_LOOKUP,
        classification=_classification_for_status(ratio.status),
        confidence=ConfidenceLevel.HIGH if ratio.status == MetricStatus.CALCULATED else ConfidenceLevel.MEDIUM,
        headline=(
            f"{ratio.display_name} for {entity_name} is "
            f"{_format_value(ratio.value, unit)}."
        ),
        evidence=evidence,
        calculations=calc,
        notes=list(ratio.notes),
        metric_hint=ratio.metric_id.value,
        entity_hint=entity_ref,
    )


def _missing_ratio(
    metric_id: MetricId,
    entity_ctx: EntityContext,
    entity_ref: EntityRef,
    ctx: ChatContext,
) -> EvidenceBundle:
    reason = _explain_missing_ratio(metric_id, entity_ctx)
    return EvidenceBundle(
        intent=ChatIntent.RATIO_LOOKUP,
        classification=AnswerClassification.UNAVAILABLE,
        confidence=ConfidenceLevel.NONE,
        headline=(
            f"{METRIC_REGISTRY[metric_id].display_name} cannot be calculated "
            f"from this dataset."
        ),
        notes=[reason] if reason else [],
        metric_hint=metric_id.value,
        entity_hint=entity_ref,
    )


_RATIO_REQUIREMENTS: Dict[MetricId, Tuple[MetricId, ...]] = {
    MetricId.GROSS_MARGIN: (MetricId.GROSS_PROFIT, MetricId.REVENUE),
    MetricId.OPERATING_MARGIN: (MetricId.OPERATING_PROFIT, MetricId.REVENUE),
    MetricId.NET_MARGIN: (MetricId.NET_PROFIT, MetricId.REVENUE),
    MetricId.ROA: (MetricId.NET_PROFIT, MetricId.ASSETS),
    MetricId.ROE: (MetricId.NET_PROFIT, MetricId.EQUITY),
    MetricId.DEBT_TO_EQUITY: (MetricId.DEBT, MetricId.EQUITY),
    MetricId.CURRENT_RATIO: (MetricId.CURRENT_ASSETS, MetricId.CURRENT_LIABILITIES),
    MetricId.QUICK_RATIO: (MetricId.CURRENT_ASSETS, MetricId.CURRENT_LIABILITIES),
    MetricId.ASSET_TURNOVER: (MetricId.REVENUE, MetricId.ASSETS),
    MetricId.RECEIVABLES_TURNOVER: (MetricId.REVENUE, MetricId.RECEIVABLES),
    MetricId.INVENTORY_TURNOVER: (MetricId.COGS, MetricId.INVENTORY),
    MetricId.INTEREST_COVERAGE: (MetricId.EBIT, MetricId.INTEREST_EXPENSE),
    MetricId.FCF_MARGIN: (MetricId.FREE_CASH_FLOW, MetricId.REVENUE),
    MetricId.COST_TO_INCOME: (MetricId.OPERATING_EXPENSES, MetricId.NET_INTEREST_INCOME),
    MetricId.NIM: (MetricId.NET_INTEREST_INCOME, MetricId.ASSETS),
    MetricId.CREDIT_DEPOSIT_RATIO: (MetricId.LOANS, MetricId.DEPOSITS),
    MetricId.PROVISION_COVERAGE: (MetricId.PROVISIONS, MetricId.GROSS_NPA),
    MetricId.CASA_RATIO: (MetricId.CASA, MetricId.DEPOSITS),
}


def _explain_missing_ratio(metric_id: MetricId, entity_ctx: EntityContext) -> str:
    needed = _RATIO_REQUIREMENTS.get(metric_id, ())
    if not needed or not entity_ctx.extraction:
        return "The required underlying metrics are unavailable."
    missing = [
        METRIC_REGISTRY[mid].display_name
        for mid in needed
        if mid not in entity_ctx.extraction.value_map
    ]
    if missing:
        return f"Missing input(s): {', '.join(missing)}."
    return "The dataset has the inputs but the denominator is zero — ratio undefined."


# ---------------------------------------------------------------------------
# Comparison helpers
# ---------------------------------------------------------------------------
def _comparison_evidence(
    row: ComparisonRow, ctx: ChatContext, *, include_market: bool
) -> List[ChatEvidence]:
    unit = row.unit
    entity_name_primary = ctx.primary.display_name
    entity_name_secondary = ctx.secondary.display_name if ctx.secondary else "Competitor"
    entity_name_market = ctx.market.display_name if ctx.market else "Market"
    out: List[ChatEvidence] = []
    if row.primary_value is not None:
        out.append(
            ChatEvidence(
                label=f"{row.display_name} ({entity_name_primary})",
                value=row.primary_value,
                display_value=_format_value(row.primary_value, unit),
                metric_id=row.metric_id.value,
                unit=unit.value,
                entity=EntityRef.PRIMARY.value,
                entity_name=entity_name_primary,
                source="benchmark_analyzer.comparisons",
                status=AnswerClassification.REPORTED,
            )
        )
    if row.secondary_value is not None:
        out.append(
            ChatEvidence(
                label=f"{row.display_name} ({entity_name_secondary})",
                value=row.secondary_value,
                display_value=_format_value(row.secondary_value, unit),
                metric_id=row.metric_id.value,
                unit=unit.value,
                entity=EntityRef.SECONDARY.value,
                entity_name=entity_name_secondary,
                source="benchmark_analyzer.comparisons",
                status=AnswerClassification.REPORTED,
            )
        )
    if include_market and row.market_value is not None:
        out.append(
            ChatEvidence(
                label=f"{row.display_name} ({entity_name_market})",
                value=row.market_value,
                display_value=_format_value(row.market_value, unit),
                metric_id=row.metric_id.value,
                unit=unit.value,
                entity=EntityRef.MARKET.value,
                entity_name=entity_name_market,
                source="benchmark_analyzer.comparisons",
                status=AnswerClassification.REPORTED,
            )
        )
    if row.percentage_gap is not None:
        out.append(
            ChatEvidence(
                label=f"{row.display_name} — gap",
                value=row.percentage_gap,
                display_value=f"{row.percentage_gap:+.2f}% ({row.status})",
                metric_id=row.metric_id.value,
                unit=MetricUnit.PERCENT.value,
                source="benchmark_analyzer.comparisons",
                status=AnswerClassification.CALCULATED,
            )
        )
    return out


def _comparison_headline(row: ComparisonRow, ctx: ChatContext, *, include_market: bool = False) -> str:
    unit = row.unit
    parts = [
        f"{row.display_name}: "
        f"{ctx.primary.display_name} {_format_value(row.primary_value, unit)}"
    ]
    if row.secondary_value is not None:
        parts.append(
            f"vs {ctx.secondary.display_name if ctx.secondary else 'competitor'} "
            f"{_format_value(row.secondary_value, unit)}"
        )
    if include_market and row.market_value is not None:
        parts.append(
            f"(market {_format_value(row.market_value, unit)})"
        )
    parts.append(f"— {row.status}")
    return " ".join(parts) + "."


# ---------------------------------------------------------------------------
# Fallback bundles
# ---------------------------------------------------------------------------
def _missing_metric(
    metric_id: MetricId,
    entity_ref: EntityRef,
    entity_ctx: EntityContext,
    ctx: ChatContext,
) -> EvidenceBundle:
    return EvidenceBundle(
        intent=ChatIntent.METRIC_LOOKUP,
        classification=AnswerClassification.UNAVAILABLE,
        confidence=ConfidenceLevel.NONE,
        headline=(
            f"{METRIC_REGISTRY[metric_id].display_name} is not available for "
            f"{_entity_label(entity_ref, ctx)} in this dataset."
        ),
        notes=[
            "This metric was not recognised in any column. Rename the column "
            "or add a column with a canonical name to enable it.",
        ],
        metric_hint=metric_id.value,
        entity_hint=entity_ref,
    )


def _no_entity_data(intent: ChatIntent, ref: EntityRef, ctx: ChatContext) -> EvidenceBundle:
    if ref == EntityRef.SECONDARY:
        msg = "No secondary / competitor dataset is loaded for this session."
    elif ref == EntityRef.MARKET:
        msg = "No market benchmark dataset is loaded for this session."
    elif ref == EntityRef.COMBINED:
        msg = "No combined merger scenario is available for this session."
    else:
        msg = "No primary dataset is loaded for this session."
    return EvidenceBundle(
        intent=intent,
        classification=AnswerClassification.UNAVAILABLE,
        confidence=ConfidenceLevel.NONE,
        headline=msg,
        entity_hint=ref,
    )


def _mode_mismatch(intent: ChatIntent, expected: str) -> EvidenceBundle:
    return EvidenceBundle(
        intent=intent,
        classification=AnswerClassification.UNAVAILABLE,
        confidence=ConfidenceLevel.NONE,
        headline=(
            f"That question requires {expected}, which is not the mode you have open. "
            "Switch modes and re-run the analysis to answer it."
        ),
    )


# ---------------------------------------------------------------------------
# Handlers — forecast, cash runway, best / worst period
# ---------------------------------------------------------------------------
def _handle_forecast(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    ar = ctx.analysis_result
    per_metric = ((ar.forecasting or {}).get("primary") or {}) if ar else {}
    wanted = query.slots.metric_ids[0] if query.slots.metric_ids else "revenue"
    fc = per_metric.get(wanted) or per_metric.get("revenue")
    if not fc:
        return _empty_bundle(
            ChatIntent.FORECAST,
            "A forecast needs at least three dated periods of a positive figure such as revenue; "
            "this dataset doesn't have them.",
        )
    metric = fc.get("metric") if wanted not in per_metric else wanted
    label = METRIC_REGISTRY[MetricId(wanted if wanted in per_metric else "revenue")].display_name
    if fc.get("status") != "estimated":
        return _empty_bundle(ChatIntent.FORECAST, (fc.get("assumptions") or ["No forecast is available."])[0])

    unit = MetricUnit.CURRENCY
    evidence: List[ChatEvidence] = []
    if fc.get("last_12_months_actual") is not None:
        evidence.append(ChatEvidence(
            label=f"{label} — last 12 months (actual)", value=fc["last_12_months_actual"],
            display_value=_format_value(fc["last_12_months_actual"], unit), metric_id=wanted,
            unit=unit.value, source="forecasting_engine", status=AnswerClassification.REPORTED,
        ))
    base = (fc.get("scenarios") or {}).get("base") or []
    for period, value in list(zip(fc.get("periods") or [], base))[:3]:
        evidence.append(ChatEvidence(
            label=f"{label} — {period} (forecast, base case)", value=value,
            display_value=_format_value(value, unit), metric_id=wanted, period=period,
            unit=unit.value, source="forecasting_engine", status=AnswerClassification.ESTIMATED,
        ))
    low = (fc.get("scenarios") or {}).get("pessimistic") or []
    high = (fc.get("scenarios") or {}).get("optimistic") or []
    notes = list(fc.get("assumptions") or [])
    if low and high and fc.get("periods"):
        notes.insert(0, f"Range for {fc['periods'][0]}: {_format_value(low[0], unit)} (pessimistic) "
                        f"to {_format_value(high[0], unit)} (optimistic).")
    bt = fc.get("backtest")
    if bt and bt.get("error_pct") is not None:
        notes.append(f"Back-test ({bt['method']}): predicted {_format_value(bt['predicted'], unit)} vs "
                     f"actual {_format_value(bt['actual'], unit)} ({bt['error_pct']:+.1f}% error).")
    return EvidenceBundle(
        intent=ChatIntent.FORECAST,
        classification=AnswerClassification.ESTIMATED,
        confidence=ConfidenceLevel.MEDIUM,
        headline=(
            f"{label} forecast in 12-month totals, assuming the historical growth of "
            f"{fc.get('annualized_historical_growth_pct', 0):+.1f}% a year continues."
        ),
        evidence=evidence,
        calculations=[CalculationTrace(
            formula="per-period growth fitted to history, projected period by period and summed per 12 months",
            result=base[0] if base else None,
            explanation=f"Method: {fc.get('method')}; {fc.get('source_observations')} observations.",
        )],
        notes=notes,
        metric_hint=metric,
    )


def _handle_cash_runway(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    ar = ctx.analysis_result
    surv = (ar.survival or {}) if ar else {}
    cash, burn, runway = surv.get("cash"), surv.get("monthly_burn"), surv.get("runway_months")
    if cash is None:
        return _empty_bundle(ChatIntent.CASH_RUNWAY, "Runway needs a cash balance, and this dataset has no cash column.")
    if burn is None:
        return _empty_bundle(
            ChatIntent.CASH_RUNWAY,
            "Runway needs dated profit or operating cash flow to measure the monthly burn; this dataset doesn't have it.",
        )
    unit = MetricUnit.CURRENCY
    evidence = [
        ChatEvidence(label="Cash (latest)", value=cash, display_value=_format_value(cash, unit),
                     metric_id="cash", unit=unit.value, source="survival_check", status=AnswerClassification.REPORTED),
        ChatEvidence(label=f"Monthly burn ({surv.get('burn_basis')}, average of last 3 periods)", value=burn,
                     display_value=_format_value(burn, unit), unit=unit.value, source="survival_check",
                     status=AnswerClassification.CALCULATED),
    ]
    if burn <= 0:
        headline = (f"The business is not burning cash: it generated about {_format_value(-burn, unit)} "
                    "a month recently, so cash isn't running down.")
        calcs: List[CalculationTrace] = []
    else:
        days = runway * 30.4
        span = f"about {runway:.1f} months" if runway >= 1 else f"about {max(1, round(days))} day(s)"
        headline = f"Cash runway is {span}: {_format_value(cash, unit)} of cash at a burn of {_format_value(burn, unit)} a month."
        evidence.append(ChatEvidence(label="Runway (months)", value=runway, display_value=f"{runway:.2f}",
                                     source="survival_check", status=AnswerClassification.CALCULATED))
        calcs = [CalculationTrace(formula="cash / monthly burn", result=runway,
                                  explanation="Burn = average loss (or operating cash outflow) of the last 3 periods, per month.")]
    notes = []
    if surv.get("negative_equity"):
        notes.append("Equity is negative: liabilities exceed assets.")
    return EvidenceBundle(
        intent=ChatIntent.CASH_RUNWAY,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.HIGH,
        headline=headline,
        evidence=evidence,
        calculations=calcs,
        notes=notes,
        metric_hint="cash",
    )


_LOW_WORDS = re.compile(r"\b(lowest|worst|smallest|minimum|least)\b", re.IGNORECASE)


def _handle_period_extreme(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    metric_id = _metric_id_from_value(query.slots.metric_ids[0]) if query.slots.metric_ids else None
    if metric_id is None:
        return _empty_bundle(ChatIntent.PERIOD_EXTREME, "Which metric should I look at?")
    entity_ctx = _entity_for(query.slots.entity, ctx) or ctx.primary
    trend = entity_ctx.trends.get(metric_id) or _derive_trend(entity_ctx, metric_id)
    if trend is None or not trend.period_series:
        return _empty_bundle(
            ChatIntent.PERIOD_EXTREME,
            f"I don't have dated values for {METRIC_REGISTRY[metric_id].display_name} to compare periods.",
        )
    lowest = bool(_LOW_WORDS.search(query.original_text))
    period, value = (min if lowest else max)(trend.period_series.items(), key=lambda kv: kv[1])
    unit = _def_unit(metric_id)
    name = METRIC_REGISTRY[metric_id].display_name
    word = "lowest" if lowest else "highest"
    others = sorted(trend.period_series.items(), key=lambda kv: kv[1], reverse=not lowest)[:3]
    evidence = [
        ChatEvidence(label=f"{name} — {p}", value=v, display_value=_format_value(v, unit), metric_id=metric_id.value,
                     period=p, unit=unit.value, source="trend_analyzer", status=AnswerClassification.REPORTED)
        for p, v in others
    ]
    return EvidenceBundle(
        intent=ChatIntent.PERIOD_EXTREME,
        classification=AnswerClassification.REPORTED,
        confidence=ConfidenceLevel.HIGH,
        headline=f"The {word} {name.lower()} was {_format_value(value, unit)} in the period ending {period} "
                 f"(out of {trend.period_count} periods).",
        evidence=evidence,
        metric_hint=metric_id.value,
    )


def _empty_bundle(intent: ChatIntent, msg: str) -> EvidenceBundle:
    return EvidenceBundle(
        intent=intent,
        classification=AnswerClassification.UNAVAILABLE,
        confidence=ConfidenceLevel.NONE,
        headline=msg,
    )


def _find(metrics: Iterable[LabeledMetric], mid: MetricId) -> Optional[LabeledMetric]:
    for m in metrics:
        if m.metric_id == mid:
            return m
    return None


# ---------------------------------------------------------------------------
# Handlers — Domain-Specific Financial Intelligence & Decision Support
# ---------------------------------------------------------------------------
def _handle_investment_decision(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    da = ctx.domain_analysis
    if not da or not da.get("investment_evaluation"):
        return _empty_bundle(
            ChatIntent.INVESTMENT_DECISION,
            "I couldn't evaluate investment capacity because no domain financial analysis is available.",
        )

    inv = da["investment_evaluation"]
    prof = da.get("profitability") or {}
    cf = da.get("cash_flow_analysis") or {}
    cap = inv.get("capacity_assessment") or {}
    sup = inv.get("supporting_metrics") or {}
    exp = inv.get("expected_returns") or {}

    decision = inv.get("decision", "POSTPONE INVESTMENT")
    domain_name = da.get("domain_display_name", "Business")

    # Structured A-G analyst response (Requirement 7)
    lines: List[str] = [
        f"A. RECOMMENDATION: {decision}",
        "",
        "B. CURRENT FINANCIAL POSITION:",
        (
            f"Net Profit: {sup['net_profit']:,.2f} ({sup.get('net_margin_pct', 0):.2f}% margin)"
            if sup.get("net_profit") is not None and sup.get("net_margin_pct") is not None
            else f"Revenue: {sup.get('revenue'):,.2f} (net profitability partially unavailable)"
            if sup.get("revenue") is not None
            else "Core profitability figures are incomplete."
        )
        + (f"; Debt-to-Equity: {sup['debt_to_equity']:.2f}x" if sup.get("debt_to_equity") is not None else "")
        + (f"; Operating Cash Flow: {sup['operating_cash_flow']:,.2f}" if sup.get("operating_cash_flow") is not None else ""),
        "",
        "C. INVESTMENT CAPACITY:",
        (
            f"Estimated internal capital capacity: {cap['estimated_internal_capacity']:,.2f} "
            f"(Cash on hand: {cap.get('cash_on_hand') if cap.get('cash_on_hand') is not None else 'Unavailable'})"
            if cap.get("estimated_internal_capacity") is not None
            else "Cash balance and operating cash flow are not reported, so internal capital capacity cannot be reliably quantified."
        ),
        "",
        "D. EXPECTED PROJECT RETURNS:",
        (
            f"Expected ROI: {exp.get('expected_roi_pct'):.2f}%, Expected Net Profit: {exp.get('expected_net_profit'):,.2f}"
            if exp.get("expected_roi_pct") is not None and exp.get("expected_net_profit") is not None
            else (
                f"Historical portfolio ROI is {prof.get('roi_pct'):.2f}%; proposed new-project capex & expected revenue were not supplied."
                if prof.get("roi_pct") is not None
                else "Expected returns for a new project cannot be computed until required investment and expected selling revenue are provided."
            )
        )
        + (f"; NPV: {inv['npv']:,.2f}" if inv.get("npv") is not None else "")
        + (f"; IRR: {inv['irr_pct']:.2f}%" if inv.get("irr_pct") is not None else ""),
        "",
        "E. RISKS:",
        "; ".join(inv.get("major_risks") or ["No material risks flagged."]),
        "",
        "F. FINAL JUSTIFICATION:",
        inv.get("financial_justification", ""),
        "",
        "G. MISSING DATA:",
        "; ".join(inv.get("missing_information") or ["All core evaluation inputs were provided."]),
    ]

    evidence: List[ChatEvidence] = [
        ChatEvidence(
            label="Investment Recommendation",
            display_value=decision,
            source=f"investment_analyzer ({domain_name})",
            status=AnswerClassification.CALCULATED,
        )
    ]
    for k, val in list(sup.items())[:6]:
        if isinstance(val, (int, float)):
            evidence.append(
                ChatEvidence(
                    label=k.replace("_", " ").title(),
                    value=float(val),
                    display_value=f"{val:,.2f}" if "pct" not in k and "ratio" not in k else f"{val:.2f}%",
                    source="investment_analyzer",
                    status=AnswerClassification.CALCULATED,
                )
            )

    conf = (
        ConfidenceLevel.HIGH
        if inv.get("confidence") == "high"
        else (ConfidenceLevel.MEDIUM if inv.get("confidence") == "medium" else ConfidenceLevel.LOW)
    )
    return EvidenceBundle(
        intent=ChatIntent.INVESTMENT_DECISION,
        classification=AnswerClassification.CALCULATED,
        confidence=conf,
        headline="\n".join(lines),
        evidence=evidence,
        notes=list(inv.get("conditions_to_change") or []),
    )


def _handle_scenario_analysis(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    import re
    from app.analysis.domain_registry import normalize_domain_id, BusinessDomain
    from app.analysis.domains.factory import get_domain_analyzer
    from app.analysis.scenario_engine import ScenarioParameters, run_scenario

    da = ctx.domain_analysis
    if not da:
        return _empty_bundle(
            ChatIntent.SCENARIO_ANALYSIS,
            "Scenario simulation requires an active dataset analysis.",
        )

    text = query.normalized_text.lower()
    pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%", text)
    pct_val = float(pct_match.group(1)) if pct_match else 10.0

    constr_pct = 0.0
    price_pct = 0.0
    vel_pct = 0.0
    int_delta = 0.0
    delay_m = 0

    if any(w in text for w in ("cost", "construction", "material", "expense")):
        constr_pct = -pct_val if any(w in text for w in ("decrease", "drop", "fall", "reduce")) else pct_val
    elif any(w in text for w in ("interest", "rate")):
        int_delta = -pct_val if any(w in text for w in ("decrease", "drop", "cut")) else pct_val
    elif any(w in text for w in ("velocity", "volume")):
        vel_pct = -pct_val if any(w in text for w in ("decrease", "drop", "fall", "slow")) else pct_val
    elif any(w in text for w in ("sales", "price", "revenue", "selling")):
        price_pct = -pct_val if any(w in text for w in ("decrease", "drop", "fall", "decline", "reduce")) else pct_val
    elif "delay" in text:
        m_match = re.search(r"(\d+)\s*month", text)
        delay_m = int(m_match.group(1)) if m_match else 6
    else:
        constr_pct = pct_val

    domain_enum = normalize_domain_id(ctx.business_domain) or BusinessDomain.GENERAL_BUSINESS
    meta = ctx.primary.row.get("metadata") or {}
    fresh = get_domain_analyzer(domain_enum).analyze(
        profile=ctx.primary.profile,
        df=ctx.primary.df,
        subcategory=meta.get("business_subcategory"),
        mapping_overrides=meta.get("column_mapping"),
    )
    prof = fresh.profitability
    derived = {
        "net_profit": prof.net_profit if prof else None,
        "total_expenses": prof.total_expenses if prof else None,
        "investment_base": fresh.extraction.values.get("equity") or (prof.total_expenses if prof else None),
    }
    outcome = run_scenario(
        domain_enum,
        values=fresh.extraction.values,
        derived=derived,
        params=ScenarioParameters(
            name=f"What-If: {query.original_text.strip()}",
            construction_cost_change_pct=constr_pct,
            selling_price_change_pct=price_pct,
            sales_velocity_change_pct=vel_pct,
            interest_rate_delta_pct=int_delta,
            delay_months=delay_m,
        ),
    )

    base = outcome.baseline
    proj = outcome.projected
    deltas = outcome.deltas

    headline = (
        f"SCENARIO RESULT (Hypothetical — not a guaranteed forecast):\n"
        f"- Expected Revenue: {base.get('expected_revenue'):,.2f} → {proj.get('expected_revenue'):,.2f} "
        f"(change: {deltas.get('expected_revenue'):+,.2f})\n"
        f"- Total Expenditure: {base.get('total_expenditure'):,.2f} → {proj.get('total_expenditure'):,.2f} "
        f"(change: {deltas.get('total_expenditure'):+,.2f})\n"
        f"- Net Profit: {base.get('net_profit'):,.2f} → {proj.get('net_profit'):,.2f} "
        f"(change: {deltas.get('net_profit'):+,.2f})"
    )
    if proj.get("profit_margin_pct") is not None and base.get("profit_margin_pct") is not None:
        headline += (
            f"\n- Profit Margin: {base['profit_margin_pct']:.2f}% → {proj['profit_margin_pct']:.2f}% "
            f"({deltas.get('profit_margin_pct'):+.2f} pp)"
        )
    if proj.get("roi_pct") is not None and base.get("roi_pct") is not None:
        headline += f"\n- ROI: {base['roi_pct']:.2f}% → {proj['roi_pct']:.2f}%"

    evidence = [
        ChatEvidence(
            label=k.replace("_", " ").title(),
            value=proj.get(k),
            display_value=f"{proj[k]:,.2f}" if proj.get(k) is not None else "—",
            source="scenario_engine",
            status=AnswerClassification.SCENARIO,
        )
        for k in ("expected_revenue", "total_expenditure", "net_profit", "profit_margin_pct", "break_even_revenue", "roi_pct")
        if proj.get(k) is not None
    ]
    return EvidenceBundle(
        intent=ChatIntent.SCENARIO_ANALYSIS,
        classification=AnswerClassification.SCENARIO,
        confidence=ConfidenceLevel.MEDIUM,
        headline=headline,
        evidence=evidence,
        notes=outcome.assumptions + [outcome.disclaimer],
    )


def _handle_project_performance(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    da = ctx.domain_analysis
    if not da:
        return _empty_bundle(ChatIntent.PROJECT_PERFORMANCE, "No domain project breakdown is available.")

    projects = da.get("project_performance") or []
    prof = da.get("profitability") or {}
    if not projects:
        return _empty_bundle(
            ChatIntent.PROJECT_PERFORMANCE,
            "No project/segment grouping column (e.g. project_name, store, department) was found in this dataset.",
        )

    ranked = sorted(
        projects,
        key=lambda p: p.get("net_profit") if p.get("net_profit") is not None else float("-inf"),
        reverse=True,
    )
    top = ranked[0]
    bottom = ranked[-1]

    text = query.normalized_text.lower()
    if "funding" in text:
        funding_candidates = [
            p for p in ranked
            if p.get("net_profit") is not None and p["net_profit"] > 0 and "operating_at_loss" not in p.get("status_flags", [])
        ]
        target = funding_candidates[0] if funding_candidates else top
        headline = (
            f"Top candidate for additional funding: {target['entity_name']} "
            f"(Net Profit: {target.get('net_profit'):,.2f}, Net Margin: {target.get('net_margin_pct', 0):.2f}%, "
            f"Status: {', '.join(target.get('status_flags', []))})."
        )
    elif "underperform" in text or "loss" in text or "least" in text or "overrun" in text:
        under = [
            p for p in ranked
            if any(f in p.get("status_flags", []) for f in ("operating_at_loss", "experiencing_cost_overruns", "insufficient_returns", "at_risk_of_becoming_unprofitable"))
        ] or [bottom]
        headline = (
            f"Underperforming / at-risk {da.get('domain_display_name', '')} projects: "
            + ", ".join(
                f"{p['entity_name']} (Net Profit: {p['net_profit']:,.2f})" if p.get("net_profit") is not None else p["entity_name"]
                for p in under[:4]
            )
            + "."
        )
    else:
        headline = (
            f"Most profitable project: {top['entity_name']} "
            + (f"(Net Profit: {top['net_profit']:,.2f}, Margin: {top.get('net_margin_pct', 0):.2f}%). " if top.get("net_profit") is not None else ". ")
            + (
                f"Least profitable: {bottom['entity_name']} (Net Profit: {bottom['net_profit']:,.2f})."
                if len(ranked) > 1 and bottom.get("net_profit") is not None
                else ""
            )
        )

    evidence = [
        ChatEvidence(
            label=p["entity_name"],
            value=p.get("net_profit"),
            display_value=(
                f"Net Profit: {p['net_profit']:,.2f} | Margin: {p.get('net_margin_pct', 0):.1f}% | Flags: {', '.join(p.get('status_flags', []))}"
                if p.get("net_profit") is not None
                else f"Revenue: {p.get('revenue', 0):,.2f}"
            ),
            source="project_performance",
            status=AnswerClassification.CALCULATED,
        )
        for p in ranked[:8]
    ]
    return EvidenceBundle(
        intent=ChatIntent.PROJECT_PERFORMANCE,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.HIGH,
        headline=headline,
        evidence=evidence,
        notes=list(prof.get("notes") or []),
    )


def _handle_cost_analysis(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    da = ctx.domain_analysis
    if not da or not da.get("cost_analysis"):
        return _empty_bundle(ChatIntent.COST_ANALYSIS, "No cost analysis is available for this dataset.")

    ca = da["cost_analysis"]
    breakdown = ca.get("cost_breakdown") or []
    largest = ca.get("largest_cost_driver")
    alerts = ca.get("abnormal_expenditure_alerts") or []

    parts: List[str] = []
    if ca.get("total_expenses") is not None:
        parts.append(f"Total expenditure is {ca['total_expenses']:,.2f}.")
    if largest:
        pct_str = f" ({largest['pct_of_revenue']:.1f}% of revenue)" if largest.get("pct_of_revenue") is not None else ""
        parts.append(f"Largest cost driver: {largest['label']} at {largest['amount']:,.2f}{pct_str}.")
    if ca.get("budget_variance_pct") is not None:
        parts.append(f"Budget variance vs estimated cost: {ca['budget_variance_pct']:+.2f}%.")
    if alerts:
        parts.append(f"Abnormal expenditure alerts: {len(alerts)} detected.")

    evidence = [
        ChatEvidence(
            label=item["label"],
            value=item["amount"],
            display_value=(
                f"{item['amount']:,.2f} ({item['pct_of_revenue']:.1f}% of revenue)"
                if item.get("pct_of_revenue") is not None
                else f"{item['amount']:,.2f}"
            ),
            source="cost_analysis",
            status=AnswerClassification.REPORTED,
        )
        for item in breakdown[:8]
    ]
    return EvidenceBundle(
        intent=ChatIntent.COST_ANALYSIS,
        classification=AnswerClassification.CALCULATED if ca.get("budget_variance_pct") is not None else AnswerClassification.REPORTED,
        confidence=ConfidenceLevel.HIGH if (breakdown or ca.get("total_expenses") is not None) else ConfidenceLevel.LOW,
        headline=" ".join(parts) or "Cost breakdown summary.",
        evidence=evidence,
        notes=[a["message"] for a in alerts[:4]],
    )


def _handle_cash_flow_analysis(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    da = ctx.domain_analysis
    if not da or not da.get("cash_flow_analysis"):
        return _empty_bundle(ChatIntent.CASH_FLOW_ANALYSIS, "No cash flow analysis is available.")

    cf = da["cash_flow_analysis"]
    recog = cf.get("revenue_recognition_distinction") or {}
    evidence: List[ChatEvidence] = []

    for label, key in (
        ("Booked Revenue", "booked_revenue"),
        ("Collected Cash", "collected_cash"),
        ("Recognized Revenue", "recognized_revenue"),
        ("Uncollected Bookings", "uncollected_bookings"),
    ):
        val = recog.get(key)
        if val is not None:
            evidence.append(
                ChatEvidence(
                    label=label,
                    value=val,
                    display_value=f"{val:,.2f}",
                    source="cash_flow_analysis",
                    status=AnswerClassification.REPORTED if key != "uncollected_bookings" else AnswerClassification.CALCULATED,
                )
            )

    for label, key in (
        ("Cash on Hand", "cash_on_hand"),
        ("Customer Outstanding Payments", "customer_outstanding_payments"),
        ("Operating Cash Flow", "operating_cash_flow"),
        ("Working Capital", "working_capital"),
        ("Payments to Contractors", "payments_to_contractors"),
        ("Supplier Liabilities", "supplier_liabilities"),
    ):
        val = cf.get(key)
        if val is not None:
            evidence.append(
                ChatEvidence(
                    label=label,
                    value=val,
                    display_value=f"{val:,.2f}",
                    source="cash_flow_analysis",
                    status=AnswerClassification.CALCULATED,
                )
            )

    if not evidence:
        return _empty_bundle(
            ChatIntent.CASH_FLOW_ANALYSIS,
            "Cash flow metrics (collected cash, operating cash flow, receivables) are not present in this dataset.",
        )

    headline = "Cash Flow & Liquidity Summary: " + ", ".join(
        f"{e.label}={e.display_value}" for e in evidence[:4]
    )
    return EvidenceBundle(
        intent=ChatIntent.CASH_FLOW_ANALYSIS,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.HIGH,
        headline=headline,
        evidence=evidence,
    )


def _handle_domain_report(query: ClassifiedQuery, ctx: ChatContext) -> EvidenceBundle:
    da = ctx.domain_analysis
    report = (da or {}).get("analyst_report")
    if not report or not report.get("sections"):
        return _empty_bundle(ChatIntent.DOMAIN_REPORT, "Structured domain intelligence report is unavailable.")

    section_count = len(report["sections"])
    mode_label = {
        AnalysisMode.SELF_ANALYSIS: "Self Analysis",
        AnalysisMode.MERGER_PARTNERSHIP_ANALYSIS: "Merger & Partnership Analysis",
        AnalysisMode.COMPETITOR_MARKET_BENCHMARK: "Competitor Benchmarking",
    }.get(ctx.analysis_mode, "Financial Analysis")

    lines: List[str] = [
        f"{report.get('domain_display_name', 'Financial')} ({mode_label}) — {section_count}-Section Intelligence Report",
        "",
    ]
    for sec in report["sections"]:
        lines.append(f"{sec['number']}. {sec['title'].upper()}")
        if sec.get("summary"):
            lines.append(sec["summary"])
        for b in (sec.get("bullets") or [])[:3]:
            lines.append(f"  - {b}")
        lines.append("")

    return EvidenceBundle(
        intent=ChatIntent.DOMAIN_REPORT,
        classification=AnswerClassification.CALCULATED,
        confidence=ConfidenceLevel.HIGH,
        headline="\n".join(lines).strip(),
        evidence=[
            ChatEvidence(
                label=f"{s['number']}. {s['title']}",
                display_value=s.get("summary"),
                source="analyst_report",
                status=AnswerClassification.CALCULATED,
            )
            for s in report["sections"][:9]
        ],
    )
