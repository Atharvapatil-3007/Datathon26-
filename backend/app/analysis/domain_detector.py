"""Automatic business domain detector.

Inspects dataset column names, sample values, and filename to suggest the most
likely BusinessDomain when the user has not explicitly selected one.
Never overrides an explicit user domain choice.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from app.analysis.domain_registry import DOMAIN_REGISTRY, BusinessDomain


@dataclass
class DomainCandidate:
    domain: BusinessDomain
    display_name: str
    confidence: float
    matched_signals: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "domain": self.domain.value,
            "display_name": self.display_name,
            "confidence": round(self.confidence, 4),
            "matched_signals": self.matched_signals,
        }


@dataclass
class DomainDetectionResult:
    suggested_domain: BusinessDomain
    confidence: float
    candidates: List[DomainCandidate] = field(default_factory=list)
    reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "suggested_domain": self.suggested_domain.value,
            "display_name": DOMAIN_REGISTRY[self.suggested_domain].display_name,
            "confidence": round(self.confidence, 4),
            "reason": self.reason,
            "candidates": [c.to_dict() for c in self.candidates],
        }


# Domain-distinctive keywords (weighted by specificity)
_DOMAIN_SIGNALS: Dict[BusinessDomain, Tuple[Tuple[str, float], ...]] = {
    BusinessDomain.REAL_ESTATE: (
        ("project_name", 2.0), ("project", 1.2), ("land_cost", 3.0), ("land_acquisition", 3.0),
        ("construction_cost", 3.0), ("building_cost", 3.0), ("sqft", 2.5), ("sq_ft", 2.5),
        ("units_sold", 2.5), ("total_units", 2.5), ("units_remaining", 2.5), ("booking_revenue", 2.5),
        ("realized_revenue", 2.0), ("completion_pct", 2.5), ("construction_progress", 2.5),
        ("architect", 2.5), ("brokerage", 2.0), ("rera", 3.0), ("contractor", 2.0),
        ("amount_received", 1.5), ("estimated_cost", 1.8), ("actual_expenditure", 1.8),
        ("builder", 2.0), ("real_estate", 2.5), ("tower", 1.5), ("flat", 1.5),
    ),
    BusinessDomain.RETAIL: (
        ("store", 2.5), ("store_name", 3.0), ("outlet", 2.5), ("sku", 2.5),
        ("product", 1.5), ("inventory", 1.5), ("stock_age", 3.0), ("footfall", 3.0),
        ("transactions", 1.5), ("pos", 2.5), ("retail", 2.5), ("cac", 2.0),
    ),
    BusinessDomain.MANUFACTURING: (
        ("raw_material", 2.5), ("manufacturing_overhead", 3.0), ("factory_overhead", 3.0),
        ("units_produced", 3.0), ("capacity_utilization", 3.0), ("installed_capacity", 2.5),
        ("scrap", 2.5), ("wastage", 2.5), ("plant", 2.0), ("production", 2.0), ("bom", 2.0),
    ),
    BusinessDomain.IT_SERVICES: (
        ("mrr", 3.0), ("arr", 3.0), ("recurring_revenue", 2.5), ("churn", 2.5),
        ("retention", 2.0), ("billable_hours", 3.0), ("utilization", 2.0), ("saas", 3.0),
        ("subscription", 2.0), ("client", 1.5), ("seat", 1.5),
    ),
    BusinessDomain.HEALTHCARE: (
        ("patient", 3.0), ("patients", 3.0), ("bed_occupancy", 3.0), ("occupied_beds", 3.0),
        ("total_beds", 3.0), ("treatment", 2.5), ("clinical", 2.5), ("department", 1.5),
        ("opd", 3.0), ("ipd", 3.0), ("hospital", 2.5), ("pharmacy", 2.0),
    ),
    BusinessDomain.HOSPITALITY: (
        ("revpar", 3.5), ("adr", 3.0), ("average_daily_rate", 3.5), ("rooms_sold", 3.0),
        ("available_rooms", 3.0), ("occupancy", 2.5), ("room_revenue", 3.0),
        ("guest", 2.5), ("guests", 2.5), ("hotel", 2.5), ("covers", 2.0), ("season", 1.5),
    ),
    BusinessDomain.TRADING: (
        ("supplier", 2.5), ("purchase_cost", 2.5), ("sales_realization", 3.0),
        ("debtor_days", 3.0), ("creditor_days", 3.0), ("wholesale", 2.5), ("trading", 2.0),
        ("shipment", 2.0), ("procurement", 2.0),
    ),
}


def detect_business_domain(
    column_names: List[str],
    *,
    filename: Optional[str] = None,
    sample_values: Optional[Dict[str, List[Any]]] = None,
) -> DomainDetectionResult:
    """Heuristically rank the best-fitting BusinessDomain from dataset schema."""
    normalized_cols = [c.strip().lower().replace("-", "_").replace(" ", "_") for c in column_names if c]
    joined_cols = " ".join(normalized_cols)
    fname = (filename or "").lower().replace("-", "_").replace(" ", "_")

    scores: Dict[BusinessDomain, float] = {d: 0.0 for d in BusinessDomain}
    signals: Dict[BusinessDomain, List[str]] = {d: [] for d in BusinessDomain}

    for domain, patterns in _DOMAIN_SIGNALS.items():
        for token, weight in patterns:
            matched_col = next((c for c in normalized_cols if token in c), None)
            if matched_col:
                scores[domain] += weight
                signals[domain].append(f"column '{matched_col}' (~{token})")
            elif token in fname:
                scores[domain] += weight * 0.6
                signals[domain].append(f"filename (~{token})")

    # Sample-value clues (lightweight boost)
    if sample_values:
        flat_samples = " ".join(
            str(v).lower()
            for vals in sample_values.values()
            for v in (vals or [])[:5]
            if v is not None
        )
        if any(w in flat_samples for w in ("residency", "heights", "towers", "plaza", "villa", "phase ")):
            scores[BusinessDomain.REAL_ESTATE] += 1.5
            signals[BusinessDomain.REAL_ESTATE].append("sample values look like property projects")
        if any(w in flat_samples for w in ("cardiology", "orthopedics", "oncology", "icu", "radiology")):
            scores[BusinessDomain.HEALTHCARE] += 1.5
            signals[BusinessDomain.HEALTHCARE].append("sample values look like medical departments")

    ranked = sorted(
        ((d, s) for d, s in scores.items() if d != BusinessDomain.GENERAL_BUSINESS),
        key=lambda kv: kv[1],
        reverse=True,
    )

    top_domain, top_score = ranked[0] if ranked else (BusinessDomain.GENERAL_BUSINESS, 0.0)
    if top_score < 2.0:
        suggested = BusinessDomain.GENERAL_BUSINESS
        confidence = 0.45
        reason = "No strong industry-specific columns detected; defaulting to General Business."
    else:
        suggested = top_domain
        confidence = min(0.98, 0.45 + top_score * 0.07)
        reason = f"Matched industry indicators: {', '.join(signals[suggested][:4])}."

    candidates = [
        DomainCandidate(
            domain=d,
            display_name=DOMAIN_REGISTRY[d].display_name,
            confidence=min(0.98, round(0.3 + s * 0.07, 4)) if s > 0 else 0.1,
            matched_signals=signals[d][:5],
        )
        for d, s in ranked[:4]
        if s > 0
    ]
    if not candidates or suggested == BusinessDomain.GENERAL_BUSINESS:
        candidates.append(
            DomainCandidate(
                domain=BusinessDomain.GENERAL_BUSINESS,
                display_name=DOMAIN_REGISTRY[BusinessDomain.GENERAL_BUSINESS].display_name,
                confidence=confidence if suggested == BusinessDomain.GENERAL_BUSINESS else 0.3,
                matched_signals=["Standard financial statement metrics"],
            )
        )

    return DomainDetectionResult(
        suggested_domain=suggested,
        confidence=confidence,
        candidates=candidates,
        reason=reason,
    )
