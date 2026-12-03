"""Hospitality / Hotels domain analyzer."""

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


class HospitalityAnalyzer:
    domain = BusinessDomain.HOSPITALITY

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
            BusinessDomain.HOSPITALITY,
            profile=profile,
            df=df,
            mapping_overrides=mapping_overrides,
            entity_field_candidates=("department", "season"),
        )
        v = extraction.values
        period = extraction.reporting_period
        revenue = safe_float(v.get("revenue"))
        cogs = safe_float(v.get("cogs"))
        opex = safe_float(v.get("operating_expenses"))
        total_exp = safe_float(v.get("total_expenses"))
        if total_exp is None and (cogs is not None or opex is not None):
            total_exp = (cogs or 0.0) + (opex or 0.0)

        rooms_sold = safe_float(v.get("rooms_sold"))
        rooms_avail = safe_float(v.get("rooms_available"))
        occ = safe_float(v.get("occupancy_rate_pct"))
        if occ is None and rooms_sold is not None and rooms_avail and rooms_avail > 0:
            occ = safe_pct(rooms_sold, rooms_avail)

        room_rev = safe_float(v.get("room_revenue")) or revenue
        adr = safe_float(v.get("adr"))
        if adr is None and room_rev is not None and rooms_sold and rooms_sold > 0:
            adr = room_rev / rooms_sold

        revpar = safe_div(room_rev, rooms_avail) if (room_rev is not None and rooms_avail and rooms_avail > 0) else None
        if revpar is None and adr is not None and occ is not None:
            revpar = adr * (occ / 100.0)

        guests = safe_float(v.get("guests"))
        rev_per_guest = safe_div(revenue, guests) if (revenue is not None and guests and guests > 0) else None

        kpis = [
            make_evidence(metric_id="occupancy_rate_pct", metric_name="Occupancy Rate", value=occ, unit="percent",
                          formula="(Rooms Sold / Available Rooms) * 100", reporting_period=period,
                          status=MetricStatus.REPORTED if "occupancy_rate_pct" in v else MetricStatus.CALCULATED),
            make_evidence(metric_id="adr", metric_name="Average Daily Rate (ADR)", value=adr, unit="currency",
                          formula="Room Revenue / Rooms Sold", reporting_period=period,
                          status=MetricStatus.REPORTED if "adr" in v else MetricStatus.CALCULATED),
            make_evidence(metric_id="revpar", metric_name="Revenue per Available Room (RevPAR)", value=revpar, unit="currency",
                          formula="Room Revenue / Available Rooms (or ADR * Occupancy)", reporting_period=period, status=MetricStatus.CALCULATED),
            make_evidence(metric_id="revenue_per_guest", metric_name="Revenue per Guest", value=rev_per_guest, unit="currency",
                          formula="Total Revenue / Guests", reporting_period=period, status=MetricStatus.CALCULATED),
        ]

        return finalize_domain_result(
            domain=BusinessDomain.HOSPITALITY,
            subcategory=subcategory,
            extraction=extraction,
            revenue=revenue,
            direct_costs=cogs,
            total_expenses=total_exp,
            industry_kpis=kpis,
            extra_derived={"occupancy_rate_pct": occ, "adr": adr, "revpar": revpar},
            revenue_analysis={"revenue": revenue, "room_revenue": room_rev, "revpar": revpar, "adr": adr, "revenue_growth_pct": compute_revenue_growth(df, extraction.mapping.field_to_column)},
            cost_analysis={"direct_costs": cogs, "operating_expenses": opex, "total_expenses": total_exp},
            cash_flow_analysis={"cash": v.get("cash"), "operating_cash_flow": v.get("operating_cash_flow")},
            investment_params=investment_params,
        )
