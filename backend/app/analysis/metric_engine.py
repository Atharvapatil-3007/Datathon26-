"""Domain-aware metric extraction and entity aggregation engine.

Turns a Phase 2 profile, optional raw DataFrame, and confirmed ColumnMappingResult
into aggregated domain field values, per-entity breakdowns (e.g. per project,
store, department), and MetricEvidence items.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from app.analysis.column_mapper import ColumnMappingResult, map_columns_for_domain
from app.analysis.domain_registry import BusinessDomain, DomainDefinition, get_domain
from app.analysis.evidence_generator import MetricEvidence, make_evidence
from app.analysis.financial_calculator import safe_float, validate_dataset_records
from app.analysis.types import MetricStatus
from app.analysis.periods import DERIVED_PERIOD_COLUMN, parse_period, safe_to_datetime


_POINT_IN_TIME_FIELDS = {
    "cash", "debt", "assets", "current_assets", "current_liabilities",
    "liabilities", "equity", "inventory", "receivables", "payables",
    "working_capital", "supplier_liabilities", "total_units", "units_remaining",
    "total_sqft", "employees", "beds_available", "rooms_available",
    "capacity_units", "customers",
}

_PERCENT_FIELDS = {
    "completion_pct", "capacity_utilization_pct", "churn_rate_pct",
    "retention_rate_pct", "employee_utilization_pct", "bed_occupancy_pct",
    "occupancy_rate_pct", "discount_rate",
}


@dataclass
class DomainExtraction:
    domain: BusinessDomain
    mapping: ColumnMappingResult
    values: Dict[str, float] = field(default_factory=dict)
    source_columns: Dict[str, List[str]] = field(default_factory=dict)
    evidence: List[MetricEvidence] = field(default_factory=list)
    reporting_period: Optional[str] = None
    period_start: Optional[str] = None
    period_end: Optional[str] = None
    row_count: int = 0
    validation_warnings: List[str] = field(default_factory=list)
    entity_column: Optional[str] = None
    entity_rows: List[Dict[str, Any]] = field(default_factory=list)
    #: Last-12-month profit / average equity, for ROI on an equity base.
    annual_return_on_equity: Optional[float] = None


def extract_domain_metrics(
    domain: BusinessDomain | str,
    *,
    profile: Optional[Dict[str, Any]] = None,
    df: Optional[pd.DataFrame] = None,
    mapping_overrides: Optional[Dict[str, Optional[str]]] = None,
    entity_field_candidates: Tuple[str, ...] = (
        "project_name", "store_name", "product_name", "plant_name",
        "project_or_client", "department", "supplier_name",
    ),
) -> DomainExtraction:
    domain_def = get_domain(domain)
    mapping = map_columns_for_domain(
        domain_def.domain_id,
        profile=profile,
        df=df,
        overrides=mapping_overrides,
    )
    field_to_col = mapping.field_to_column
    period_col = _resolve_period_column(df, field_to_col.get("period_date"))

    period_start, period_end = _extract_period_range(profile, df, period_col)
    reporting_period = (
        f"{period_start} to {period_end}"
        if period_start and period_end and period_start != period_end
        else (period_end or period_start)
    )

    validation_warnings = validate_dataset_records(df, field_to_col)
    if mapping.needs_confirmation:
        cols = ", ".join(m.source_column for m in mapping.ambiguous_columns)
        validation_warnings.append(
            f"Ambiguous column mapping detected for: {cols}. Review or confirm column mappings for highest accuracy."
        )

    entity_col: Optional[str] = None
    for cand in entity_field_candidates:
        if cand in field_to_col:
            entity_col = field_to_col[cand]
            break

    values: Dict[str, float] = {}
    source_columns: Dict[str, List[str]] = {}
    evidence: List[MetricEvidence] = []

    date_col = period_col
    row_count = int(len(df)) if df is not None else int((profile or {}).get("overview", {}).get("rows") or 0)

    for fid, col_name in field_to_col.items():
        fdef = domain_def.fields.get(fid)
        if not fdef or fdef.data_type in ("text", "date"):
            continue
        val, status, assumptions = _aggregate_field(
            fid=fid,
            col_name=col_name,
            data_type=fdef.data_type,
            profile=profile,
            df=df,
            date_col=date_col,
            entity_col=entity_col,
        )
        if val is not None:
            values[fid] = val
            source_columns[fid] = [col_name]
        evidence.append(
            make_evidence(
                metric_id=fid,
                metric_name=fdef.display_name,
                value=val,
                unit=fdef.data_type,
                formula=f"Aggregated from column '{col_name}'",
                source_columns=[col_name],
                reporting_period=reporting_period,
                status=status if val is not None else MetricStatus.UNAVAILABLE,
                assumptions=assumptions,
                data_limitations=[] if val is not None else [f"Column '{col_name}' contained no numeric values."],
            )
        )

    entity_rows = _build_entity_breakdown(
        df=df,
        field_to_col=field_to_col,
        entity_col=entity_col,
        date_col=date_col,
        domain_def=domain_def,
    )

    annual_roe = None
    try:
        from app.analysis.domains.common import annual_ratio

        annual_roe = annual_ratio(df, field_to_col, "net_profit", "equity")
    except Exception:  # noqa: BLE001 — totals still work without it
        annual_roe = None

    return DomainExtraction(
        annual_return_on_equity=annual_roe,
        domain=domain_def.domain_id,
        mapping=mapping,
        values=values,
        source_columns=source_columns,
        evidence=evidence,
        reporting_period=reporting_period,
        period_start=period_start,
        period_end=period_end,
        row_count=row_count,
        validation_warnings=validation_warnings,
        entity_column=entity_col,
        entity_rows=entity_rows,
    )


def _aggregate_field(
    *,
    fid: str,
    col_name: str,
    data_type: str,
    profile: Optional[Dict[str, Any]],
    df: Optional[pd.DataFrame],
    date_col: Optional[str],
    entity_col: Optional[str],
) -> tuple[Optional[float], MetricStatus, List[str]]:
    assumptions: List[str] = []
    if df is not None and col_name in df.columns:
        series = pd.to_numeric(df[col_name], errors="coerce").dropna()
        if series.empty:
            return None, MetricStatus.UNAVAILABLE, []

        if fid in _PERCENT_FIELDS or data_type == "percent" or fid == "adr":
            return float(series.mean()), MetricStatus.REPORTED, ["Mean across reported rows."]

        if fid in _POINT_IN_TIME_FIELDS and date_col and date_col in df.columns:
            # If entity_col exists and has multiple entities, sum latest per entity
            if entity_col and entity_col in df.columns:
                working = df[[entity_col, date_col, col_name]].copy()
                working["_dt"] = safe_to_datetime(working[date_col], date_col, working)
                working["_val"] = pd.to_numeric(working[col_name], errors="coerce")
                working = working.dropna(subset=["_val"]).sort_values("_dt")
                if not working.empty:
                    latest_per_entity = working.groupby(entity_col, dropna=False)["_val"].last()
                    return float(latest_per_entity.sum()), MetricStatus.REPORTED, [
                        f"Sum of latest period values per {entity_col}."
                    ]
            # Otherwise take latest row across periods
            working = df[[date_col, col_name]].copy()
            working["_dt"] = safe_to_datetime(working[date_col], date_col, working)
            working["_val"] = pd.to_numeric(working[col_name], errors="coerce")
            working = working.dropna(subset=["_dt", "_val"]).sort_values("_dt")
            if not working.empty:
                latest_dt = working["_dt"].max()
                latest_vals = working[working["_dt"] == latest_dt]["_val"]
                return float(latest_vals.sum()), MetricStatus.REPORTED, [
                    "Latest reported period snapshot."
                ]

        if fid in _POINT_IN_TIME_FIELDS:
            # A balance with no date column: summing rows may double count
            # repeated snapshots, so flag it as an approximation.
            return float(series.sum()), MetricStatus.ESTIMATED, [
                "Balance summed across rows (no date column to pick the latest period) - approximate."
            ]
        return float(series.sum()), MetricStatus.REPORTED, ["Summed across dataset rows."]

    # Fallback to Phase 2 profile stats if df isn't available
    for c in (profile or {}).get("column_profiles") or []:
        if c.get("name") == col_name:
            stats = c.get("statistics") or {}
            if fid in _PERCENT_FIELDS or data_type == "percent":
                val = safe_float(stats.get("mean"))
                return val, MetricStatus.REPORTED, ["Mean from Phase 2 profile."]
            if fid in _POINT_IN_TIME_FIELDS and stats.get("latest_value") is not None:
                val = safe_float(stats.get("latest_value"))
                return val, MetricStatus.REPORTED, ["Latest period value from Phase 2 profile."]
            val = safe_float(stats.get("sum"))
            if val is None:
                val = safe_float(stats.get("mean"))
            return val, MetricStatus.REPORTED, ["Aggregated from Phase 2 profile."]
    return None, MetricStatus.UNAVAILABLE, []


def _build_entity_breakdown(
    *,
    df: Optional[pd.DataFrame],
    field_to_col: Dict[str, str],
    entity_col: Optional[str],
    date_col: Optional[str],
    domain_def: DomainDefinition,
) -> List[Dict[str, Any]]:
    if df is None or df.empty or not entity_col or entity_col not in df.columns:
        return []

    rows_out: List[Dict[str, Any]] = []
    grouped = df.groupby(entity_col, dropna=True, sort=False)
    for entity_name, sub_df in grouped:
        entry: Dict[str, Any] = {"entity_name": str(entity_name), "row_count": int(len(sub_df))}
        for fid, col_name in field_to_col.items():
            fdef = domain_def.fields.get(fid)
            if not fdef or fdef.data_type in ("text", "date") or col_name not in sub_df.columns:
                continue
            s = pd.to_numeric(sub_df[col_name], errors="coerce").dropna()
            if s.empty:
                continue
            if fid in _PERCENT_FIELDS or fdef.data_type == "percent" or fid == "adr":
                entry[fid] = float(s.mean())
            elif fid in _POINT_IN_TIME_FIELDS and date_col and date_col in sub_df.columns and len(sub_df) > 1:
                tmp = sub_df[[date_col, col_name]].copy()
                tmp["_dt"] = safe_to_datetime(tmp[date_col], date_col, tmp)
                tmp["_v"] = pd.to_numeric(tmp[col_name], errors="coerce")
                tmp = tmp.dropna(subset=["_v"]).sort_values("_dt")
                entry[fid] = float(tmp["_v"].iloc[-1]) if not tmp.empty else float(s.iloc[-1])
            else:
                entry[fid] = float(s.sum())
        rows_out.append(entry)
    return rows_out


def _resolve_period_column(df: Optional[pd.DataFrame], mapped: Optional[str]) -> Optional[str]:
    """The column to use as the time axis.

    The mapped "period" column may be a bare ``month`` (1-12) or ``year``
    that is not a date on its own; then fall back to the period derived from
    year + month (``periods.derive_period_column``).
    """
    if df is None:
        return mapped
    # The mapped column must be a date *on its own*: parts of the engine work
    # on sub-frames that don't carry the companion year column.
    if mapped and mapped in df.columns and parse_period(df[mapped], mapped) is not None:
        # A bare year is coarser than year + month: prefer the derived period.
        if DERIVED_PERIOD_COLUMN in df.columns and mapped in _derived_sources(df):
            return DERIVED_PERIOD_COLUMN
        return mapped
    if DERIVED_PERIOD_COLUMN in df.columns:
        return DERIVED_PERIOD_COLUMN
    return None if mapped and mapped in df.columns else mapped


def _derived_sources(df: pd.DataFrame) -> List[str]:
    from app.analysis.periods import find_year_column

    year = find_year_column(df)
    return [year] if year else []


def _extract_period_range(
    profile: Optional[Dict[str, Any]],
    df: Optional[pd.DataFrame],
    date_col: Optional[str],
) -> tuple[Optional[str], Optional[str]]:
    if df is not None and date_col and date_col in df.columns:
        parsed = safe_to_datetime(df[date_col], date_col, df).dropna()
        if not parsed.empty:
            return parsed.min().strftime("%Y-%m-%d"), parsed.max().strftime("%Y-%m-%d")
    for c in (profile or {}).get("column_profiles") or []:
        if c.get("column_class") in ("date", "datetime"):
            stats = c.get("statistics") or {}
            return (
                str(stats["min"]) if stats.get("min") else None,
                str(stats["max"]) if stats.get("max") else None,
            )
    return None, None
