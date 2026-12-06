"""Self financial analysis.

Assembles the full ``AnalysisResult`` for ``AnalysisMode.SELF_ANALYSIS``.

Pipeline:
    dataset_id
      \u2193
    load persisted Phase 2 profile + optional DataFrame
      \u2193
    metric_extractor  -> LabeledMetric list + value_map + shape/period info
      \u2193
    ratio_engine      -> CALCULATED ratios
      \u2193
    trend_analyzer    -> period-over-period growth rates
      \u2193
    health_scorer     -> dimensional health score
      \u2193
    insight_engine    -> observations / analysis / recommendations
      \u2193
    AnalysisResult(mode=SELF_ANALYSIS)
"""

from __future__ import annotations

import re

import time
from typing import Any, Dict, List, Optional

import pandas as pd

from app.analysis.dataset_loader import load_dataset_bundle
from app.analysis.exceptions import InsufficientDataError
from app.analysis.health_scorer import HealthInputs, score_health
from app.analysis.insight_engine import generate_self_insights
from app.analysis.survival import assess_survival
from app.analysis.health_scorer import cap_partial_grade
from app.analysis.forecasting_engine import build_entity_forecasts, forecast_columns
from app.analysis.metric_extractor import ExtractionResult, extract_metrics
from app.analysis.ratio_engine import compute_ratios
from app.analysis.trend_analyzer import analyze_trends
from app.analysis.dataset_loader import data_load_warnings
from app.analysis.sanity_checks import balance_sheet_checks
from app.analysis.types import (
    AnalysisMode,
    AnalysisResult,
    Confidence,
    EntitySnapshot,
    LabeledMetric,
    MetricId,
    MetricStatus,
    Priority,
    RiskItem,
)
from app.utils.logging import get_logger


log = get_logger(__name__)


# Metrics we consider "core" for a financial dataset. Coverage of these
# feeds the ``Confidence.metric_coverage`` score.
_CORE_METRICS = (
    MetricId.REVENUE,
    MetricId.NET_PROFIT,
    MetricId.OPERATING_PROFIT,
    MetricId.ASSETS,
    MetricId.LIABILITIES,
    MetricId.EQUITY,
    MetricId.CASH,
)


def run_self_analysis(
    dataset_id: str,
    *,
    display_name: Optional[str] = None,
    user_id: Optional[str] = None,
    business_domain: Optional[str] = None,
    business_subcategory: Optional[str] = None,
    mapping_overrides: Optional[Dict[str, Optional[str]]] = None,
    investment_params: Optional[Dict[str, Any]] = None,
) -> AnalysisResult:
    """Public entrypoint used by the API layer."""
    from app.analysis.domain_intelligence import (
        merge_domain_labeled_metrics,
        resolve_domain_for_datasets,
        run_domain_profile,
    )
    from app.analysis.domain_registry import BusinessDomain

    started = time.perf_counter()

    row, df = load_dataset_bundle(dataset_id, user_id=user_id)
    profile: Dict[str, Any] = row.get("profile") or {}
    metadata: Dict[str, Any] = row.get("metadata") or {}
    filename = display_name or row.get("original_filename") or dataset_id

    # Resolve domain: explicit arg -> saved dataset metadata -> auto-detect + mismatch check
    resolved_domain, resolved_sub, domain_warnings = resolve_domain_for_datasets(
        business_domain,
        business_subcategory,
        (row, df),
    )
    resolved_overrides = mapping_overrides if mapping_overrides is not None else metadata.get("column_mapping")

    log.info(
        "self_analysis_started",
        dataset_id=dataset_id,
        filename=filename,
        business_domain=resolved_domain.value,
        subcategory=resolved_sub,
    )

    # 1. Run domain-specific analysis engine.
    domain_result = run_domain_profile(
        resolved_domain,
        row=row,
        df=df,
        subcategory=resolved_sub,
        mapping_overrides=resolved_overrides,
        investment_params=investment_params,
    )

    # 2. Extract base metrics (existing generic pipeline for full compatibility).
    extraction = extract_metrics(profile, df=df)
    has_domain_values = bool(domain_result.extraction.values)
    if not extraction.metrics and not has_domain_values:
        raise InsufficientDataError(
            "No recognized financial metrics were found in this dataset. "
            "Add columns like 'revenue', 'net profit', 'assets', etc.",
            details={"detected_shape": extraction.detected_shape},
        )

    # Backfill LabeledMetrics & value_map from domain analyzer if generic extractor missed domain-only columns
    metrics_list = merge_domain_labeled_metrics(extraction, domain_result)

    # 3. Compute ratios.
    ratios = compute_ratios(extraction.value_map, extraction.annual)

    # 4. Trends (needs the raw DataFrame + date column).
    date_column = _find_date_column(profile)
    numerical_names = _numerical_column_names(profile)
    trends = analyze_trends(df, date_column, numerical_names) if df is not None else {}
    _attach_trends_to_metrics(metrics_list, trends)

    # 5. Health score (prefer domain health score when specialized domain has rich dimensions).
    generic_health = score_health(
        HealthInputs(
            value_map=extraction.value_map,
            ratios=ratios,
            trends=trends,
        )
    )
    health = generic_health
    if (
        resolved_domain != BusinessDomain.GENERAL_BUSINESS
        and domain_result.health_score is not None
        and domain_result.health_score.dimensions
    ):
        health = cap_partial_grade(domain_result.health_score)

    # 6. Insights.
    bundle = generate_self_insights(metrics_list, ratios, trends, health)

    # 6b. Survival check (cash runway, solvency) goes ahead of everything else.
    survival = assess_survival(extraction.value_map, trends)

    # 7. Merge domain-specific risks, strengths, weaknesses, opportunities, recommendations
    risk_items: List[RiskItem] = list(survival.risks)
    seen_risk_titles = {r.title for r in risk_items}
    if resolved_domain != BusinessDomain.GENERAL_BUSINESS and domain_result.risk_assessment:
        for r in domain_result.risk_assessment.risks:
            if r.title not in seen_risk_titles:
                risk_items.append(r)
                seen_risk_titles.add(r.title)
    for r_text in bundle.risks:
        if r_text not in seen_risk_titles:
            risk_items.append(RiskItem(severity=Priority.MEDIUM, title=r_text, description=r_text))
            seen_risk_titles.add(r_text)

    recs = list(bundle.recommendations)
    if resolved_domain != BusinessDomain.GENERAL_BUSINESS and domain_result.recommendations:
        domain_recs = [r.to_insight() for r in domain_result.recommendations]
        recs = domain_recs + recs
    recs = list(survival.recommendations) + recs

    strengths = _distinct_findings(domain_result.strengths + bundle.strengths)
    weaknesses = _distinct_findings(survival.weaknesses + domain_result.weaknesses + bundle.weaknesses)
    opportunities = list(dict.fromkeys(domain_result.opportunities + bundle.opportunities))

    # 8. Assemble entity snapshot + result.
    entity = EntitySnapshot(
        entity_id=dataset_id,
        display_name=filename,
        metrics=metrics_list + ratios,
        period_start=extraction.period_start or domain_result.extraction.period_start,
        period_end=extraction.period_end or domain_result.extraction.period_end,
        entity_type=resolved_domain.value,
        notes=extraction.warnings,
    )

    summary = _summary_text(filename, extraction, ratios, health)
    if resolved_domain != BusinessDomain.GENERAL_BUSINESS and domain_result.analyst_report:
        summary = f"[{domain_result.domain_display_name}] {domain_result.analyst_report.sections[0].summary}"

    all_warnings = list(
        dict.fromkeys(
            data_load_warnings(row)
            + list(extraction.warnings)
            + list(domain_result.warnings)
            + domain_warnings
            + balance_sheet_checks(extraction.value_map)
        )
    )

    result = AnalysisResult(
        mode=AnalysisMode.SELF_ANALYSIS,
        primary_entity=entity,
        financial_health=health,
        metrics=metrics_list,
        ratios=ratios,
        insights=bundle.insights,
        recommendations=recs,
        strengths=strengths,
        weaknesses=weaknesses,
        opportunities=opportunities,
        risks=risk_items,
        summary_text=summary,
        warnings=all_warnings,
        confidence=_build_confidence(extraction, df, trends),
        domain_analysis=domain_result.to_dict(),
        survival=survival.to_dict(),
        forecasting=_self_forecasts(df, date_column, extraction),
    )

    log.info(
        "self_analysis_completed",
        dataset_id=dataset_id,
        business_domain=resolved_domain.value,
        metrics=len(metrics_list),
        ratios=len(ratios),
        insights=len(bundle.insights) + len(recs),
        health_score=health.overall_score,
        duration_ms=int((time.perf_counter() - started) * 1000),
    )
    return result


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
_FIGURE = re.compile(r"[-+]?\d+(?:\.\d+)?%")
_THEMES = ("revenue", "sales", "margin", "loss", "profit")


def _distinct_findings(items: List[str]) -> List[str]:
    """Drop exact repeats and items restating the same figure on the same theme."""
    seen: set = set()
    out: List[str] = []
    for text in items:
        lower = text.lower()
        figure = _FIGURE.search(text)
        theme = next((t for t in _THEMES if t in lower), None)
        key = (figure.group().lstrip("+"), theme) if figure and theme else lower
        if key in seen:
            continue
        seen.add(key)
        out.append(text)
    return out


def _self_forecasts(df, date_column: Optional[str], extraction) -> Dict[str, Any]:
    """Revenue / profit outlook in 12-month totals (empty without dates)."""
    if df is None or not date_column:
        return {}
    try:
        per_metric = build_entity_forecasts(df, date_column, columns=forecast_columns(extraction))
    except Exception as exc:  # noqa: BLE001 — a forecast must never break the analysis
        log.warning("self_forecast_failed", error=type(exc).__name__)
        return {}
    if not per_metric:
        return {}
    return {"primary": per_metric, "scope": "company forecast in 12-month totals", "status": "estimated"}


def _find_date_column(profile: Dict[str, Any]) -> Optional[str]:
    for c in profile.get("column_profiles") or []:
        if c.get("column_class") in ("date", "datetime"):
            return c.get("name")
    return None


def _numerical_column_names(profile: Dict[str, Any]) -> List[str]:
    return [
        c.get("name")
        for c in profile.get("column_profiles") or []
        if c.get("column_class") == "numerical" and c.get("name")
    ]


def _attach_trends_to_metrics(
    metrics: List[LabeledMetric], trends: Dict[MetricId, "object"]
) -> None:
    """Fold the ``period_series`` from each trend into the corresponding metric."""
    from app.analysis.trend_analyzer import TrendResult

    trend_map: Dict[MetricId, TrendResult] = trends  # type: ignore[assignment]
    for m in metrics:
        t = trend_map.get(m.metric_id)
        if t and t.period_series:
            m.period_series = t.period_series
            if t.growth_rate is not None:
                m.notes.append(
                    f"Total change across observed periods: {t.growth_rate:+.1f}%."
                )


def _build_confidence(
    extraction: ExtractionResult,
    df: Optional[pd.DataFrame],
    trends: Dict[MetricId, "object"],
) -> Confidence:
    covered = sum(1 for mid in _CORE_METRICS if mid in extraction.value_map)
    metric_coverage = covered / len(_CORE_METRICS)

    period_coverage: Optional[float] = None
    if df is not None and len(df) > 0:
        period_coverage = min(1.0, len(df) / 12)  # 12 periods \u2248 full year of monthlies

    overall = metric_coverage
    if period_coverage is not None:
        overall = 0.6 * metric_coverage + 0.4 * period_coverage

    notes = []
    if metric_coverage < 0.4:
        notes.append(
            "Fewer than 40% of core financial metrics were identified in the dataset."
        )
    if not trends:
        notes.append("Period-over-period trends could not be computed for this dataset.")
    return Confidence(
        overall=overall,
        metric_coverage=metric_coverage,
        period_coverage=period_coverage,
        notes=notes,
    )


def _summary_text(
    display_name: str,
    extraction: ExtractionResult,
    ratios: List[LabeledMetric],
    health,
) -> str:
    revenue = _value(extraction, MetricId.REVENUE)
    net_profit = _value(extraction, MetricId.NET_PROFIT)
    net_margin = _ratio_value(ratios, MetricId.NET_MARGIN)

    parts: List[str] = [f"Financial snapshot for '{display_name}'."]

    if revenue is not None:
        parts.append(f"Aggregate revenue: {revenue:,.0f}.")
    if net_profit is not None:
        parts.append(f"Net profit: {net_profit:,.0f}.")
    if net_margin is not None:
        parts.append(f"Net margin: {net_margin:.2f}%.")
    parts.append(
        f"Overall financial health score is {health.overall_score:.1f}/100 (grade {health.grade})."
    )
    return " ".join(parts)


def _value(extraction: ExtractionResult, mid: MetricId) -> Optional[float]:
    return extraction.value_map.get(mid)


def _ratio_value(ratios: List[LabeledMetric], mid: MetricId) -> Optional[float]:
    for r in ratios:
        if r.metric_id == mid and r.status != MetricStatus.UNAVAILABLE:
            return r.value
    return None
