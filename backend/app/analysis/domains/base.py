"""Base contracts and shared DomainAnalysisResult dataclass for all domain modules."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Protocol

import pandas as pd

from app.analysis.domain_registry import BusinessDomain
from app.analysis.evidence_generator import AnalystReport, MetricEvidence
from app.analysis.investment_analyzer import InvestmentEvaluation
from app.analysis.metric_engine import DomainExtraction
from app.analysis.profitability_analyzer import ProfitabilitySummary
from app.analysis.recommendation_engine import ActionRecommendation
from app.analysis.risk_analyzer import RiskAssessment
from app.analysis.scenario_engine import ScenarioOutcome
from app.analysis.types import HealthScore, LabeledMetric


@dataclass
class DomainAnalysisResult:
    domain: BusinessDomain
    domain_display_name: str
    subcategory: Optional[str]
    extraction: DomainExtraction
    revenue_analysis: Dict[str, Any] = field(default_factory=dict)
    cost_analysis: Dict[str, Any] = field(default_factory=dict)
    profitability: Optional[ProfitabilitySummary] = None
    cash_flow_analysis: Dict[str, Any] = field(default_factory=dict)
    project_performance: List[Dict[str, Any]] = field(default_factory=list)
    industry_kpis: List[MetricEvidence] = field(default_factory=list)
    risk_assessment: Optional[RiskAssessment] = None
    investment_evaluation: Optional[InvestmentEvaluation] = None
    scenarios: List[ScenarioOutcome] = field(default_factory=list)
    recommendations: List[ActionRecommendation] = field(default_factory=list)
    opportunities: List[str] = field(default_factory=list)
    strengths: List[str] = field(default_factory=list)
    weaknesses: List[str] = field(default_factory=list)
    analyst_report: Optional[AnalystReport] = None
    evidence: List[MetricEvidence] = field(default_factory=list)
    labeled_metrics: List[LabeledMetric] = field(default_factory=list)
    health_score: Optional[HealthScore] = None
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "domain": self.domain.value,
            "domain_display_name": self.domain_display_name,
            "subcategory": self.subcategory,
            "mapping": self.extraction.mapping.to_dict(),
            "reporting_period": self.extraction.reporting_period,
            "revenue_analysis": self.revenue_analysis,
            "cost_analysis": self.cost_analysis,
            "profitability": self.profitability.to_dict() if self.profitability else None,
            "cash_flow_analysis": self.cash_flow_analysis,
            "project_performance": self.project_performance,
            "industry_kpis": [k.to_dict() for k in self.industry_kpis],
            "risk_assessment": self.risk_assessment.to_dict() if self.risk_assessment else None,
            "investment_evaluation": self.investment_evaluation.to_dict() if self.investment_evaluation else None,
            "scenarios": [s.to_dict() for s in self.scenarios],
            "recommendations": [r.to_dict() for r in self.recommendations],
            "opportunities": self.opportunities,
            "strengths": self.strengths,
            "weaknesses": self.weaknesses,
            "analyst_report": self.analyst_report.to_dict() if self.analyst_report else None,
            "evidence": [e.to_dict() for e in self.evidence],
            "warnings": self.warnings,
        }


class DomainAnalyzer(Protocol):
    domain: BusinessDomain

    def analyze(
        self,
        *,
        profile: Optional[Dict[str, Any]] = None,
        df: Optional[pd.DataFrame] = None,
        subcategory: Optional[str] = None,
        mapping_overrides: Optional[Dict[str, Optional[str]]] = None,
        investment_params: Optional[Dict[str, Any]] = None,
    ) -> DomainAnalysisResult:
        ...
