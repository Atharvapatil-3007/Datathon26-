"""Healthcare domain analyzer."""

from __future__ import annotations

from typing import Any, Dict, Optional

import pandas as pd

from app.analysis.domain_registry import BusinessDomain
from app.analysis.domains.base import DomainAnalysisResult
from app.analysis.domains.common import compute_revenue_growth, finalize_domain_result
from app.analysis.evidence_generator import make_evidence
from app.analysis.financial_calculator import safe_div, safe_float, safe_pct
from app.analysis.metric_engine import extract_domain_metrics
from app.analysis.types import MetricStatus


class HealthcareAnalyzer:
    domain = BusinessDomain.HEALTHCARE

    def analyze(
        self,
        *,
        profile: Optional[Dict[str, Any]] = None,
        df: Optional[pd.DataFrame] = None,
        subcategory: Optional[str] = None,
        mapping_overrides: Optional[Dict[str, Optional[str]]] = None,
        investment_params: Optional[Dict[str, Any]] = None,
    ) -> DomainAnalysisResult:
        extraction = extract_domain_metrics(
            BusinessDomain.HEALTHCARE,
            profile=profile,
            df=df,
            mapping_overrides=mapping_overrides,
            entity_field_candidates=("department",),
        )
        v = extraction.values
        period = extraction.reporting_period
        revenue = safe_float(v.get("revenue"))
        treatment_cost = safe_float(v.get("treatment_cost")) or safe_float(v.get("cogs"))
        staff_cost = safe_float(v.get("staff_cost"))
        opex = safe_float(v.get("operating_expenses"))
        total_exp = safe_float(v.get("total_expenses"))
        if total_exp is None:
            parts = [x for x in (treatment_cost, staff_cost, opex) if x is not None]
            total_exp = sum(parts) if parts else None

        patients = safe_float(v.get("patients"))
        rev_per_patient = safe_div(revenue, patients) if (revenue is not None and patients and patients > 0) else None
        avg_treat_cost = safe_div(treatment_cost or total_exp, patients) if patients and patients > 0 else None
        staff_pct = safe_pct(staff_cost, revenue)
        bed_occ = safe_float(v.get("bed_occupancy_pct"))
        if bed_occ is None and v.get("beds_occupied") is not None and v.get("beds_available"):
            bed_occ = safe_pct(v["beds_occupied"], v["beds_available"])

        kpis = [
            make_evidence(metric_id="revenue_per_patient", metric_name="Revenue per Patient", value=rev_per_patient, unit="currency",
                          formula="Total Revenue / Patient Visits", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="avg_treatment_cost", metric_name="Average Treatment Cost", value=avg_treat_cost, unit="currency",
                          formula="Clinical / Total Cost / Patients", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="staff_cost_pct", metric_name="Staff Cost % of Revenue", value=staff_pct, unit="percent",
                          formula="(Staff Cost / Revenue) * 100", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="bed_occupancy_pct", metric_name="Bed Occupancy Rate", value=bed_occ, unit="percent",
                          formula="(Occupied Beds / Available Beds) * 100", reporting_period=period,
                          status=MetricStatus.REPORTED if "bed_occupancy_pct" in v else MetricStatus.CALCULATED),
        ]

        return finalize_domain_result(
            domain=BusinessDomain.HEALTHCARE,
            subcategory=subcategory,
            extraction=extraction,
            revenue=revenue,
            direct_costs=treatment_cost,
            total_expenses=total_exp,
            industry_kpis=kpis,
            extra_derived={"bed_occupancy_pct": bed_occ, "staff_cost_pct": staff_pct},
            revenue_analysis={"revenue": revenue, "patients": patients, "revenue_per_patient": rev_per_patient, "revenue_growth_pct": compute_revenue_growth(df, extraction.mapping.field_to_column)},
            cost_analysis={"treatment_cost": treatment_cost, "staff_cost": staff_cost, "operating_expenses": opex, "total_expenses": total_exp},
            cash_flow_analysis={"cash": v.get("cash"), "operating_cash_flow": v.get("operating_cash_flow"), "receivables": v.get("receivables")},
            investment_params=investment_params,
        )
