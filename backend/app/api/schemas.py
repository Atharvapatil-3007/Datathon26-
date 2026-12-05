"""Shared request models for payloads that echo an analysis back to the API.

``/analysis/solutions`` and ``/ai/explain`` receive the AnalysisResult the
frontend got earlier. It used to be accepted as a bare ``dict``, so a
malformed body (``"metrics": "x"``, ``"primary_entity": 5`` …) crashed with
a 500. These models check the *shape* of every field the server reads and
reply 422 otherwise; unknown fields are kept as-is (``extra="allow"``) so
newer analysis fields still pass through.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class _Lenient(BaseModel):
    model_config = ConfigDict(extra="allow")


class EntityPayload(_Lenient):
    entity_id: Optional[str] = None
    display_name: Optional[str] = None
    metrics: List[Dict[str, Any]] = Field(default_factory=list)
    period_start: Optional[str] = None
    period_end: Optional[str] = None


class CombinedScenarioPayload(_Lenient):
    metrics: List[Dict[str, Any]] = Field(default_factory=list)


class AnalysisPayload(_Lenient):
    mode: Optional[str] = None
    primary_entity: Optional[EntityPayload] = None
    secondary_entity: Optional[EntityPayload] = None
    market_entity: Optional[EntityPayload] = None
    metrics: List[Dict[str, Any]] = Field(default_factory=list)
    ratios: List[Dict[str, Any]] = Field(default_factory=list)
    weaknesses: List[Optional[str]] = Field(default_factory=list)
    strengths: List[Optional[str]] = Field(default_factory=list)
    risks: List[Dict[str, Any]] = Field(default_factory=list)
    combined_scenario: Optional[CombinedScenarioPayload] = None

    def as_dict(self) -> Dict[str, Any]:
        """Plain dict for the analysis code (unknown fields included)."""
        return self.model_dump(mode="python")


class InvestmentParams(BaseModel):
    """Optional proposed-investment inputs for NPV / IRR / ROI evaluation."""

    model_config = ConfigDict(extra="ignore")

    proposed_investment: Optional[float] = None
    proposed_land_cost: Optional[float] = None
    proposed_construction_cost: Optional[float] = None
    expected_selling_revenue: Optional[float] = None
    discount_rate_pct: Optional[float] = Field(default=None, ge=-100, le=1000)
    cash_flow_schedule: Optional[List[float]] = Field(default=None, max_length=600)

    def as_dict(self) -> Dict[str, Any]:
        return self.model_dump(exclude_none=True)
