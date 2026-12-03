"""Evidence structure and 10-section analyst report generator.

Every calculated metric carries full provenance:
  * metric_name, calculated_value, formula, source_columns, reporting_period
  * calculation_status: REPORTED | CALCULATED | ESTIMATED | SCENARIO | UNAVAILABLE
  * assumptions, data_limitations
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.analysis.financial_calculator import safe_float
from app.analysis.types import MetricStatus


@dataclass
class MetricEvidence:
    metric_id: str
    metric_name: str
    value: Optional[float]
    display_value: str
    unit: str
    formula: str
    source_columns: List[str] = field(default_factory=list)
    reporting_period: Optional[str] = None
    status: MetricStatus = MetricStatus.CALCULATED
    assumptions: List[str] = field(default_factory=list)
    data_limitations: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "metric_id": self.metric_id,
            "metric_name": self.metric_name,
            "value": safe_float(self.value),
            "display_value": self.display_value,
            "unit": self.unit,
            "formula": self.formula,
            "source_columns": list(self.source_columns),
            "reporting_period": self.reporting_period,
            "status": self.status.value,
            "status_label": self.status.value.upper(),
            "assumptions": list(self.assumptions),
            "data_limitations": list(self.data_limitations),
        }


@dataclass
class AnalystReportSection:
    number: int
    key: str
    title: str
    summary: str
    bullets: List[str] = field(default_factory=list)
    supporting_metrics: List[str] = field(default_factory=list)
    status: str = "available"  # "available" | "partial" | "unavailable"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "number": self.number,
            "key": self.key,
            "title": self.title,
            "summary": self.summary,
            "bullets": list(self.bullets),
            "supporting_metrics": list(self.supporting_metrics),
            "status": self.status,
        }


@dataclass
class AnalystReport:
    """10-section structured industry-specific financial analyst report."""

    domain: str
    domain_display_name: str
    subcategory: Optional[str]
    sections: List[AnalystReportSection] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "domain": self.domain,
            "domain_display_name": self.domain_display_name,
            "subcategory": self.subcategory,
            "sections": [s.to_dict() for s in self.sections],
        }

    def to_markdown(self) -> str:
        lines: List[str] = []
        for s in self.sections:
            lines.append(f"{s.number}. {s.title.upper()}")
            if s.summary:
                lines.append(s.summary)
            for b in s.bullets:
                lines.append(f"- {b}")
            lines.append("")
        return "\n".join(lines).strip()


def format_metric_display(value: Optional[float], unit: str) -> str:
    val = safe_float(value)
    if val is None:
        return "Unavailable"
    if unit == "percent":
        return f"{val:.2f}%"
    if unit == "ratio":
        return f"{val:.2f}x"
    if unit == "count":
        return f"{val:,.0f}"
    if unit == "days":
        return f"{val:,.1f} days"
    if unit == "area":
        return f"{val:,.0f} sq ft"
    return f"{val:,.2f}"


def make_evidence(
    *,
    metric_id: str,
    metric_name: str,
    value: Optional[float],
    unit: str,
    formula: str,
    source_columns: Optional[List[str]] = None,
    reporting_period: Optional[str] = None,
    status: MetricStatus = MetricStatus.CALCULATED,
    assumptions: Optional[List[str]] = None,
    data_limitations: Optional[List[str]] = None,
) -> MetricEvidence:
    clean_val = safe_float(value)
    effective_status = MetricStatus.UNAVAILABLE if clean_val is None else status
    return MetricEvidence(
        metric_id=metric_id,
        metric_name=metric_name,
        value=clean_val,
        display_value=format_metric_display(clean_val, unit),
        unit=unit,
        formula=formula,
        source_columns=list(source_columns or []),
        reporting_period=reporting_period,
        status=effective_status,
        assumptions=list(assumptions or []),
        data_limitations=list(data_limitations or []),
    )
