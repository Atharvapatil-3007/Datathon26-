"""Merger / partnership analysis.

Assembles the ``AnalysisResult`` for ``AnalysisMode.MERGER_PARTNERSHIP_ANALYSIS``.

Pipeline:
    (primary_id, secondary_id, deal_type?)
      \u2193
    load both bundles (profile + optional DataFrame)
      \u2193
    metric_extractor for each
      \u2193
    _check_compatibility  (schema overlap, unit / period sanity)
      \u2193
    _build_combined_scenario
        \u2192 sum matching *base* metrics, recalculate ratios from combined base
        \u2192 every combined metric labelled MetricStatus.SCENARIO
      \u2193
    _identify_synergies + _identify_risks
      \u2193
    _attractiveness_score
      \u2193
    insight_engine.generate_merger_insights
      \u2193
    AnalysisResult
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

from app.analysis.dataset_loader import load_dataset_bundle
from app.analysis.exceptions import (
    IncompatibleDatasetsError,
    InsufficientDataError,
)
from app.analysis.health_scorer import HealthInputs, score_health
from app.analysis.insight_engine import generate_merger_insights
from app.analysis.metric_extractor import ExtractionResult, extract_metrics
from app.analysis.metric_registry import get_definition
from app.analysis.ratio_engine import compute_ratios
from app.analysis.forecasting_engine import build_entity_forecasts, forecast_columns
from app.analysis.dataset_loader import data_load_warnings
from app.analysis.sanity_checks import balance_sheet_checks
from app.analysis.types import (
    AnalysisMode,
    AnalysisResult,
    CombinedScenario,
    Confidence,
    EntitySnapshot,
    HealthScore,
    Insight,
    InsightKind,
    LabeledMetric,
    MetricDirection,
    MetricId,
    MetricStatus,
    Priority,
    RiskItem,
    SynergyItem,
)
from app.utils.logging import get_logger


log = get_logger(__name__)


# Base metrics that are *additive* under a merger scenario (flow + stock).
_ADDITIVE_METRICS: Tuple[MetricId, ...] = (
    MetricId.REVENUE,
    MetricId.COGS,
    MetricId.GROSS_PROFIT,
    MetricId.OPERATING_EXPENSES,
    MetricId.EXPENSES_TOTAL,
    MetricId.OPERATING_PROFIT,
    MetricId.EBITDA,
    MetricId.EBIT,
    MetricId.INTEREST_EXPENSE,
    MetricId.INTEREST_INCOME,
    MetricId.TAX,
    MetricId.NET_PROFIT,
    MetricId.ASSETS,
    MetricId.CURRENT_ASSETS,
    MetricId.NON_CURRENT_ASSETS,
    MetricId.CASH,
    MetricId.INVENTORY,
    MetricId.RECEIVABLES,
    MetricId.LIABILITIES,
    MetricId.CURRENT_LIABILITIES,
    MetricId.DEBT,
    MetricId.EQUITY,
    MetricId.WORKING_CAPITAL,
    MetricId.CASH_FLOW_OPERATIONS,
    MetricId.FREE_CASH_FLOW,
    MetricId.CAPEX,
    MetricId.CUSTOMERS,
    MetricId.TRANSACTIONS,
    MetricId.ORDERS,
    MetricId.EMPLOYEES,
    MetricId.DEPOSITS,
    MetricId.CASA,
    MetricId.LOANS,
    MetricId.NET_INTEREST_INCOME,
    MetricId.NON_INTEREST_INCOME,
    MetricId.GROSS_NPA,
    MetricId.NET_NPA,
    MetricId.PROVISIONS,
)


def run_merger_analysis(
    primary_dataset_id: str,
    secondary_dataset_id: str,
    *,
    deal_type: Optional[str] = None,
    primary_display_name: Optional[str] = None,
    secondary_display_name: Optional[str] = None,
    user_id: Optional[str] = None,
    business_domain: Optional[str] = None,
    business_subcategory: Optional[str] = None,
    primary_mapping_overrides: Optional[Dict[str, Optional[str]]] = None,
    secondary_mapping_overrides: Optional[Dict[str, Optional[str]]] = None,
) -> AnalysisResult:
    from app.analysis.domain_intelligence import (
        evaluate_domain_merger,
        merge_domain_labeled_metrics,
        resolve_domain_for_datasets,
        run_domain_profile,
    )
    from app.analysis.domain_registry import BusinessDomain

    started = time.perf_counter()

    if primary_dataset_id == secondary_dataset_id:
        raise IncompatibleDatasetsError(
            "Primary and secondary datasets must be different.",
        )

    a_row, a_df = load_dataset_bundle(primary_dataset_id, user_id=user_id)
    b_row, b_df = load_dataset_bundle(secondary_dataset_id, user_id=user_id)

    a_profile = a_row.get("profile") or {}
    b_profile = b_row.get("profile") or {}

    a_name = primary_display_name or a_row.get("original_filename") or primary_dataset_id
    b_name = secondary_display_name or b_row.get("original_filename") or secondary_dataset_id

    resolved_domain, resolved_sub, domain_mismatch_warnings = resolve_domain_for_datasets(
        business_domain,
        business_subcategory,
        (a_row, a_df),
        (b_row, b_df),
    )

    log.info(
        "merger_analysis_started",
        primary=primary_dataset_id,
        secondary=secondary_dataset_id,
        deal_type=deal_type,
        business_domain=resolved_domain.value,
        subcategory=resolved_sub,
    )

    # --- Domain Intelligence on both companies (same centralized engine) ---
    a_domain_res = run_domain_profile(
        resolved_domain,
        row=a_row,
        df=a_df,
        subcategory=resolved_sub,
        mapping_overrides=primary_mapping_overrides,
    )
    b_domain_res = run_domain_profile(
        resolved_domain,
        row=b_row,
        df=b_df,
        subcategory=resolved_sub,
        mapping_overrides=secondary_mapping_overrides,
    )

    # --- Extract both (generic + domain backfill if domain-only columns) ---
    a_extract = extract_metrics(a_profile, df=a_df)
    b_extract = extract_metrics(b_profile, df=b_df)

    has_domain_a = bool(a_domain_res.extraction.values)
    has_domain_b = bool(b_domain_res.extraction.values)
    if (not a_extract.metrics and not has_domain_a) or (not b_extract.metrics and not has_domain_b):
        raise InsufficientDataError(
            "Both datasets need at least one recognized financial metric.",
        )

    a_metrics_base = merge_domain_labeled_metrics(a_extract, a_domain_res)
    b_metrics_base = merge_domain_labeled_metrics(b_extract, b_domain_res)

    a_ratios = compute_ratios(a_extract.value_map, a_extract.annual)
    b_ratios = compute_ratios(b_extract.value_map, b_extract.annual)

    # --- Compatibility check -------------------------------------------------
    warnings = _check_compatibility(a_extract, b_extract, a_row, b_row, deal_type)
    warnings += balance_sheet_checks(a_extract.value_map, a_name)
    warnings += balance_sheet_checks(b_extract.value_map, b_name)
    warnings = data_load_warnings(a_row, a_name) + data_load_warnings(b_row, b_name) + warnings
    warnings = list(dict.fromkeys(warnings + domain_mismatch_warnings))

    # --- Build combined scenario --------------------------------------------
    combined_scenario, combined_value_map, combined_ratios = _build_combined_scenario(
        a_extract.value_map, b_extract.value_map
    )

    # --- Health scores -------------------------------------------------------
    combined_health = score_health(
        HealthInputs(value_map=combined_value_map, ratios=combined_ratios, trends={})
    )

    # --- Domain Merger Intelligence -----------------------------------------
    merger_domain_payload = evaluate_domain_merger(
        domain=resolved_domain,
        subcategory=resolved_sub,
        primary_name=a_name,
        secondary_name=b_name,
        primary_res=a_domain_res,
        secondary_res=b_domain_res,
        deal_type=deal_type,
        mismatch_warnings=domain_mismatch_warnings,
    )

    # --- Synergies + risks (merge domain + generic without duplicates) ------
    generic_synergies = _identify_synergies(a_extract.value_map, b_extract.value_map)
    domain_synergy_objs = [
        SynergyItem(
            kind=s["kind"],
            title=s["title"],
            description=s["description"],
            magnitude_hint=s.get("magnitude_hint"),
            supporting_metrics=s.get("supporting_metrics", []),
        )
        for s in merger_domain_payload.get("synergies", [])
    ]
    synergies: List[SynergyItem] = []
    seen_syn = set()
    for s in (domain_synergy_objs + generic_synergies):
        if s.title not in seen_syn:
            synergies.append(s)
            seen_syn.add(s.title)

    generic_risks = _identify_risks(
        a_value_map=a_extract.value_map,
        b_value_map=b_extract.value_map,
        combined_value_map=combined_value_map,
        combined_ratios=combined_ratios,
    )
    domain_risk_objs = [
        RiskItem(
            severity=Priority(r["severity"]),
            title=r["title"],
            description=r["description"],
            supporting_metrics=r.get("supporting_metrics", []),
        )
        for r in merger_domain_payload.get("risks", [])
    ]
    risks: List[RiskItem] = []
    seen_risk = set()
    for r in (domain_risk_objs + generic_risks):
        if r.title not in seen_risk:
            risks.append(r)
            seen_risk.add(r.title)

    # --- Attractiveness score -----------------------------------------------
    attractiveness = _attractiveness_score(
        combined_health=combined_health,
        combined_ratios=combined_ratios,
        primary_value_map=a_extract.value_map,
        secondary_value_map=b_extract.value_map,
        synergies=synergies,
        risks=risks,
    )

    # --- Insights ------------------------------------------------------------
    metrics_a_by_id = _metrics_by_id(a_metrics_base + a_ratios)
    metrics_b_by_id = _metrics_by_id(b_metrics_base + b_ratios)
    metrics_c_by_id = _metrics_by_id(combined_scenario.metrics + combined_ratios)

    bundle = generate_merger_insights(
        primary_metrics=metrics_a_by_id,
        secondary_metrics=metrics_b_by_id,
        combined_metrics=metrics_c_by_id,
        synergies=synergies,
        risks=risks,
    )

    m_rec = merger_domain_payload.get("merger_recommendation") or {}
    recommendations = list(bundle.recommendations)
    if m_rec.get("recommendation"):
        recommendations.insert(
            0,
            Insight(
                kind=InsightKind.RECOMMENDATION,
                text=f"[{m_rec['recommendation']}] {m_rec.get('rationale', '')}",
                related_metrics=["revenue", "net_profit", "debt_to_equity"],
                priority=Priority.HIGH,
            ),
        )
    for cond in (m_rec.get("conditions") or [])[:2]:
        recommendations.append(
            Insight(
                kind=InsightKind.RECOMMENDATION,
                text=cond,
                related_metrics=[],
                priority=Priority.MEDIUM,
            )
        )

    strengths = list(dict.fromkeys(
        [f"{a_name}: {s}" for s in a_domain_res.strengths[:2]]
        + [f"{b_name}: {s}" for s in b_domain_res.strengths[:2]]
        + bundle.strengths
    ))
    weaknesses = list(dict.fromkeys(
        [f"{a_name}: {w}" for w in a_domain_res.weaknesses[:2]]
        + [f"{b_name}: {w}" for w in b_domain_res.weaknesses[:2]]
        + bundle.weaknesses
    ))
    opportunities = list(dict.fromkeys(
        [s.title + ": " + s.description for s in domain_synergy_objs[:3]]
        + bundle.opportunities
    ))

    # --- Assemble ------------------------------------------------------------
    primary_entity = EntitySnapshot(
        entity_id=primary_dataset_id,
        display_name=a_name,
        metrics=a_metrics_base + a_ratios,
        period_start=a_extract.period_start or a_domain_res.extraction.period_start,
        period_end=a_extract.period_end or a_domain_res.extraction.period_end,
        entity_type=resolved_domain.value,
    )
    secondary_entity = EntitySnapshot(
        entity_id=secondary_dataset_id,
        display_name=b_name,
        metrics=b_metrics_base + b_ratios,
        period_start=b_extract.period_start or b_domain_res.extraction.period_start,
        period_end=b_extract.period_end or b_domain_res.extraction.period_end,
        entity_type=resolved_domain.value,
    )

    forecasting = {
        "primary": build_entity_forecasts(
            a_df,
            _find_date_column(a_profile),
            columns=forecast_columns(a_extract),
        ),
        "secondary": build_entity_forecasts(
            b_df,
            _find_date_column(b_profile),
            columns=forecast_columns(b_extract),
        ),
        "scope": "standalone company forecasts",
        "merger_adjusted": "Not produced because synergy value, integration cost, and purchase terms are not available.",
        "status": "estimated",
    }

    base_summary = _summary_text(
        a_name, b_name, deal_type, combined_health, attractiveness
    )
    if resolved_domain != BusinessDomain.GENERAL_BUSINESS and m_rec.get("recommendation"):
        summary_text = (
            f"[{merger_domain_payload['domain_display_name']}] Recommendation: "
            f"{m_rec['recommendation']}. {m_rec.get('rationale', '')} {base_summary}"
        )
    else:
        summary_text = base_summary

    result = AnalysisResult(
        mode=AnalysisMode.MERGER_PARTNERSHIP_ANALYSIS,
        primary_entity=primary_entity,
        secondary_entity=secondary_entity,
        combined_scenario=combined_scenario,
        financial_health=combined_health,
        metrics=[],  # metrics live in the entity snapshots
        ratios=combined_ratios,
        synergies=synergies,
        risks=risks,
        strengths=strengths,
        weaknesses=weaknesses,
        opportunities=opportunities,
        insights=bundle.insights,
        recommendations=recommendations,
        summary_text=summary_text,
        warnings=list(dict.fromkeys(warnings + merger_domain_payload.get("warnings", []))),
        confidence=_confidence(a_extract, b_extract),
        domain_analysis=merger_domain_payload,
        forecasting=forecasting,
    )

    # Extend recommendations with a top-line attractiveness note.
    result.warnings.append(
        f"Combination Attractiveness Score: {attractiveness:.1f}/100 "
        f"\u2014 analytical support only, not investment advice."
    )

    log.info(
        "merger_analysis_completed",
        primary=primary_dataset_id,
        secondary=secondary_dataset_id,
        business_domain=resolved_domain.value,
        recommendation=m_rec.get("recommendation"),
        synergies=len(synergies),
        risks=len(risks),
        attractiveness=attractiveness,
        duration_ms=int((time.perf_counter() - started) * 1000),
    )
    return result


# ---------------------------------------------------------------------------
# Shared forecast helpers
# ---------------------------------------------------------------------------
def _find_date_column(profile: Dict[str, Any]) -> Optional[str]:
    for column in profile.get("column_profiles") or []:
        if isinstance(column, dict) and column.get("column_class") in ("date", "datetime"):
            name = column.get("name")
            if name:
                return name
    return None


# ---------------------------------------------------------------------------
# Compatibility
# ---------------------------------------------------------------------------
def _check_compatibility(
    a: ExtractionResult,
    b: ExtractionResult,
    a_row: Dict[str, Any],
    b_row: Dict[str, Any],
    deal_type: Optional[str],
) -> List[str]:
    warnings: List[str] = []

    # Metric overlap
    overlap = set(a.value_map) & set(b.value_map)
    if not overlap:
        warnings.append(
            "No overlapping financial metrics between the two datasets \u2014 "
            "combined view will be very limited."
        )
    elif len(overlap) < 3:
        warnings.append(
            f"Only {len(overlap)} overlapping metric(s) between the datasets \u2014 "
            "combined figures should be interpreted cautiously."
        )

    # Time-period compatibility
    if a.period_start and b.period_start:
        if a.period_start[:4] != b.period_start[:4]:
            warnings.append(
                f"Period start differs (primary begins {a.period_start[:10]}, "
                f"secondary begins {b.period_start[:10]}) \u2014 combined figures "
                "may mix different reporting periods."
            )

    # Row-scale sanity: massively different data volumes are a heuristic warning.
    a_rows = int((a_row.get("row_count") or 0))
    b_rows = int((b_row.get("row_count") or 0))
    if a_rows and b_rows:
        ratio = max(a_rows, b_rows) / max(1, min(a_rows, b_rows))
        if ratio > 100:
            warnings.append(
                f"Datasets differ by ~{ratio:.0f}x in row count \u2014 they may "
                "represent very different granularities (e.g. quarterly vs transactional)."
            )

    # Unit / currency \u2014 we don't infer, but we flag if there's an explicit hint mismatch.
    a_unit = (a_row.get("metadata") or {}).get("unit_hint")
    b_unit = (b_row.get("metadata") or {}).get("unit_hint")
    if a_unit and b_unit and a_unit != b_unit:
        warnings.append(
            f"Declared unit hint differs (primary: {a_unit}, secondary: {b_unit}) "
            "\u2014 verify that both datasets use the same currency / scale before "
            "trusting combined figures."
        )

    if deal_type and deal_type.lower() not in ("merger", "acquisition", "partnership"):
        warnings.append(
            f"Unrecognised deal_type '{deal_type}' \u2014 defaulting to a generic combination."
        )

    return warnings


# ---------------------------------------------------------------------------
# Combined scenario
# ---------------------------------------------------------------------------
def _build_combined_scenario(
    a: Dict[MetricId, float], b: Dict[MetricId, float]
) -> Tuple[CombinedScenario, Dict[MetricId, float], List[LabeledMetric]]:
    combined_map: Dict[MetricId, float] = {}
    combined_metrics: List[LabeledMetric] = []

    for mid in _ADDITIVE_METRICS:
        va = a.get(mid)
        vb = b.get(mid)
        if va is None and vb is None:
            continue
        combined_val = (va or 0.0) + (vb or 0.0)
        combined_map[mid] = combined_val
        definition = get_definition(mid)

        note_bits: List[str] = []
        if va is None:
            note_bits.append("primary company value unavailable \u2014 treated as 0")
        if vb is None:
            note_bits.append("secondary company value unavailable \u2014 treated as 0")
        if not note_bits:
            note_bits.append(f"primary + secondary = {va:,.2f} + {vb:,.2f}")

        combined_metrics.append(
            LabeledMetric(
                metric_id=mid,
                display_name=definition.display_name,
                value=combined_val,
                unit=definition.unit,
                status=MetricStatus.SCENARIO,
                direction=definition.direction,
                confidence=0.85 if (va is not None and vb is not None) else 0.55,
                notes=note_bits,
            )
        )

    # Recalculate ratios from combined *base* values \u2014 never sum ratios.
    combined_ratios_raw = compute_ratios(combined_map)
    combined_ratios: List[LabeledMetric] = []
    for r in combined_ratios_raw:
        r.status = MetricStatus.SCENARIO
        r.notes.insert(0, "Recalculated from combined base metrics.")
        combined_ratios.append(r)

    caveats = [
        "Combined figures are a hypothetical scenario, not a forecast.",
        "Every value is the arithmetic sum of the two standalone datasets.",
        "Overlap between customer bases, product lines, and geographies is not adjusted for.",
        "Ratios have been recalculated from combined base metrics rather than averaged.",
    ]

    scenario = CombinedScenario(
        label="Combined Scenario \u2014 Not a Forecast",
        metrics=combined_metrics,
        caveats=caveats,
    )
    return scenario, combined_map, combined_ratios


# ---------------------------------------------------------------------------
# Synergy identification (conservative)
# ---------------------------------------------------------------------------
def _identify_synergies(
    a: Dict[MetricId, float], b: Dict[MetricId, float]
) -> List[SynergyItem]:
    out: List[SynergyItem] = []

    # ---- Revenue synergies ------------------------------------------------
    if MetricId.CUSTOMERS in a and MetricId.CUSTOMERS in b:
        combined = (a[MetricId.CUSTOMERS] or 0) + (b[MetricId.CUSTOMERS] or 0)
        out.append(
            SynergyItem(
                kind="revenue",
                title="Expanded customer base",
                description=(
                    f"Combined customer count could reach {combined:,.0f} \u2014 "
                    "opens cross-sell opportunities across both books, "
                    "subject to overlap."
                ),
                magnitude_hint="material" if combined >= 1_000_000 else "small",
                supporting_metrics=[MetricId.CUSTOMERS.value],
            )
        )

    if MetricId.REVENUE in a and MetricId.REVENUE in b:
        out.append(
            SynergyItem(
                kind="revenue",
                title="Revenue scale",
                description=(
                    "Combining top lines could support higher fixed-cost absorption, "
                    "increased bargaining power with suppliers, and greater investment capacity."
                ),
                magnitude_hint="material",
                supporting_metrics=[MetricId.REVENUE.value],
            )
        )

    # ---- Cost synergies ---------------------------------------------------
    if MetricId.OPERATING_EXPENSES in a and MetricId.OPERATING_EXPENSES in b:
        out.append(
            SynergyItem(
                kind="cost",
                title="Overlapping operating overhead",
                description=(
                    "Both companies incur operating expenses; overlap in administrative, "
                    "technology, and back-office functions may be consolidatable, "
                    "though the magnitude cannot be quantified from the data alone."
                ),
                magnitude_hint="insufficient_data",
                supporting_metrics=[MetricId.OPERATING_EXPENSES.value],
            )
        )

    if MetricId.EMPLOYEES in a and MetricId.EMPLOYEES in b:
        out.append(
            SynergyItem(
                kind="cost",
                title="Workforce optimization",
                description=(
                    "Combined headcount opens the possibility of consolidating "
                    "duplicated roles, particularly in support functions. "
                    "The size of savings depends on business overlap."
                ),
                magnitude_hint="insufficient_data",
                supporting_metrics=[MetricId.EMPLOYEES.value],
            )
        )

    # ---- Bank-specific ----------------------------------------------------
    if MetricId.DEPOSITS in a and MetricId.DEPOSITS in b:
        combined_dep = (a[MetricId.DEPOSITS] or 0) + (b[MetricId.DEPOSITS] or 0)
        out.append(
            SynergyItem(
                kind="revenue",
                title="Deposit base scale",
                description=(
                    f"Combined deposit base of {combined_dep:,.0f} increases funding "
                    "capacity and stability, potentially enabling further loan growth."
                ),
                magnitude_hint="material",
                supporting_metrics=[MetricId.DEPOSITS.value],
            )
        )

    return out


# ---------------------------------------------------------------------------
# Risk identification
# ---------------------------------------------------------------------------
def _identify_risks(
    *,
    a_value_map: Dict[MetricId, float],
    b_value_map: Dict[MetricId, float],
    combined_value_map: Dict[MetricId, float],
    combined_ratios: List[LabeledMetric],
) -> List[RiskItem]:
    risks: List[RiskItem] = []
    ratios_by_id = {r.metric_id: r for r in combined_ratios}

    # Combined leverage
    de = ratios_by_id.get(MetricId.DEBT_TO_EQUITY)
    if de and de.value is not None and de.value > 2.0:
        risks.append(
            RiskItem(
                severity=Priority.HIGH,
                title="High combined leverage",
                description=(
                    f"Combined debt-to-equity of {de.value:.2f} exceeds 2.0, indicating "
                    "the merged balance sheet would carry significant refinancing "
                    "and interest-rate risk."
                ),
                supporting_metrics=[MetricId.DEBT_TO_EQUITY.value, MetricId.DEBT.value],
            )
        )

    # Margin dilution
    combined_net_margin = ratios_by_id.get(MetricId.NET_MARGIN)
    if combined_net_margin and combined_net_margin.value is not None and combined_net_margin.value < 5:
        risks.append(
            RiskItem(
                severity=Priority.MEDIUM,
                title="Thin combined profitability",
                description=(
                    f"Combined net margin of {combined_net_margin.value:.2f}% leaves "
                    "little cushion for integration costs, market shocks, or one-off "
                    "impairments."
                ),
                supporting_metrics=[MetricId.NET_MARGIN.value],
            )
        )

    # Either party loss-making
    for label, vm in (("primary", a_value_map), ("secondary", b_value_map)):
        np_val = vm.get(MetricId.NET_PROFIT)
        if np_val is not None and np_val < 0:
            risks.append(
                RiskItem(
                    severity=Priority.HIGH,
                    title=f"{label.capitalize()} company is loss-making",
                    description=(
                        f"The {label} company shows negative net profit "
                        f"({np_val:,.0f}) \u2014 combined profitability inherits this drag."
                    ),
                    supporting_metrics=[MetricId.NET_PROFIT.value],
                )
            )

    # High combined liabilities relative to equity
    combined_liab = combined_value_map.get(MetricId.LIABILITIES)
    combined_eq = combined_value_map.get(MetricId.EQUITY)
    if combined_liab is not None and combined_eq is not None and combined_eq > 0:
        ratio = combined_liab / combined_eq
        if ratio > 3.0:
            risks.append(
                RiskItem(
                    severity=Priority.HIGH,
                    title="Elevated combined liabilities",
                    description=(
                        f"Combined liabilities are {ratio:.1f}x combined equity \u2014 "
                        "the consolidated capital structure would be aggressive."
                    ),
                    supporting_metrics=[MetricId.LIABILITIES.value, MetricId.EQUITY.value],
                )
            )

    # Loan-book concentration (banking)
    combined_loans = combined_value_map.get(MetricId.LOANS)
    combined_gnpa = combined_value_map.get(MetricId.GROSS_NPA)
    if combined_loans and combined_gnpa and combined_loans > 0:
        gnpa_pct = combined_gnpa / combined_loans * 100
        if gnpa_pct > 6:
            risks.append(
                RiskItem(
                    severity=Priority.HIGH,
                    title="Elevated combined NPA ratio",
                    description=(
                        f"Combined gross NPA would be {gnpa_pct:.2f}% of the loan book "
                        "\u2014 asset-quality integration will require close attention."
                    ),
                    supporting_metrics=[MetricId.GROSS_NPA.value, MetricId.LOANS.value],
                )
            )

    # Data limitations always flagged
    risks.append(
        RiskItem(
            severity=Priority.LOW,
            title="Data-limitation risk",
            description=(
                "Combined figures assume no overlap in customers, products, or "
                "geographies. Real-world integration adjustments, one-off costs, "
                "and regulatory considerations are not modelled."
            ),
        )
    )
    return risks


# ---------------------------------------------------------------------------
# Attractiveness score (configurable)
# ---------------------------------------------------------------------------
from dataclasses import dataclass as _dataclass


@_dataclass(frozen=True)
class AttractivenessWeights:
    """Coefficients for the merger Combination Attractiveness Score.

    A finance SME can construct a custom instance to tune the model without
    touching the module. The default coefficients below deliberately keep
    combined health as the dominant driver and cap synergy / risk swings.
    """

    base_score: float = 50.0
    health_delta_weight: float = 0.4        # how much (combined_health - 50) counts
    revenue_uplift_multiplier: float = 0.12  # +N pts per 1 % of secondary/primary revenue
    revenue_uplift_cap: float = 15.0
    loss_making_penalty: float = 8.0        # per side that shows negative net profit
    material_synergy_weight: float = 3.0    # per material synergy
    material_synergy_cap: float = 10.0
    high_risk_penalty: float = 6.0          # per HIGH-severity risk
    high_risk_cap: float = 20.0


DEFAULT_ATTRACTIVENESS_WEIGHTS = AttractivenessWeights()


def _attractiveness_score(
    *,
    combined_health: HealthScore,
    combined_ratios: List[LabeledMetric],
    primary_value_map: Dict[MetricId, float],
    secondary_value_map: Dict[MetricId, float],
    synergies: List[SynergyItem],
    risks: List[RiskItem],
    weights: AttractivenessWeights = DEFAULT_ATTRACTIVENESS_WEIGHTS,
) -> float:
    """0-100 score. Explainable + bounded. Never presented as advice."""
    score = weights.base_score

    # Health of the combined balance sheet is the biggest driver.
    score += (combined_health.overall_score - 50) * weights.health_delta_weight

    # Revenue scale uplift for the primary company.
    rev_a = primary_value_map.get(MetricId.REVENUE)
    rev_b = secondary_value_map.get(MetricId.REVENUE)
    if rev_a and rev_b and rev_a > 0:
        uplift_pct = rev_b / rev_a * 100
        score += min(weights.revenue_uplift_cap, uplift_pct * weights.revenue_uplift_multiplier)

    # Penalise if either company is loss-making.
    for vm in (primary_value_map, secondary_value_map):
        np = vm.get(MetricId.NET_PROFIT)
        if np is not None and np < 0:
            score -= weights.loss_making_penalty

    # Reward material synergies.
    material = sum(1 for s in synergies if s.magnitude_hint == "material")
    score += min(weights.material_synergy_cap, material * weights.material_synergy_weight)

    # Penalise high-severity risks.
    high_risks = sum(1 for r in risks if r.severity == Priority.HIGH)
    score -= min(weights.high_risk_cap, high_risks * weights.high_risk_penalty)

    return max(0.0, min(100.0, score))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _metrics_by_id(metrics: List[LabeledMetric]) -> Dict[MetricId, LabeledMetric]:
    return {m.metric_id: m for m in metrics if m.value is not None}


def _confidence(a: ExtractionResult, b: ExtractionResult) -> Confidence:
    overlap = set(a.value_map) & set(b.value_map)
    total = set(a.value_map) | set(b.value_map)
    metric_coverage = len(overlap) / max(1, len(total))
    return Confidence(
        overall=metric_coverage,
        metric_coverage=metric_coverage,
        notes=[
            f"{len(overlap)} metric(s) overlap; {len(total) - len(overlap)} "
            "appear in only one of the two datasets.",
        ],
    )


def _summary_text(
    a_name: str,
    b_name: str,
    deal_type: Optional[str],
    combined_health: HealthScore,
    attractiveness: float,
) -> str:
    verb = {
        "merger": "merging with",
        "acquisition": "acquiring",
        "partnership": "partnering with",
    }.get((deal_type or "").lower(), "combining with")

    return (
        f"Hypothetical scenario: {a_name} {verb} {b_name}. "
        f"Combined financial health score: {combined_health.overall_score:.1f}/100 "
        f"(grade {combined_health.grade}). "
        f"Combination Attractiveness Score: {attractiveness:.1f}/100. "
        "This is analytical support based on standalone data \u2014 not a forecast or advice."
    )
