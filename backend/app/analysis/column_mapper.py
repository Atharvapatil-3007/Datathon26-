"""Intelligent domain-aware column mapping engine.

Maps arbitrary uploaded column names into canonical fields for the selected
business domain using:
  1. Column names & regex specificity
  2. Data types / Phase 2 column_class
  3. Sample values (range checks for percentages, text vs numeric validation)
  4. Domain selection
  5. Ambiguity detection & user confirmation / override support
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from app.analysis.domain_registry import (
    BusinessDomain,
    CanonicalFieldDef,
    DomainDefinition,
    get_domain,
)


@dataclass
class MappingCandidate:
    canonical_field: str
    display_name: str
    confidence: float
    reason: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "canonical_field": self.canonical_field,
            "display_name": self.display_name,
            "confidence": round(self.confidence, 4),
            "reason": self.reason,
        }


@dataclass
class ColumnMappingItem:
    source_column: str
    canonical_field: Optional[str]
    display_name: Optional[str]
    data_type: str
    confidence: float
    status: str  # "mapped" | "ambiguous" | "unmapped" | "confirmed"
    candidates: List[MappingCandidate] = field(default_factory=list)
    sample_values: List[Any] = field(default_factory=list)
    reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_column": self.source_column,
            "canonical_field": self.canonical_field,
            "display_name": self.display_name,
            "data_type": self.data_type,
            "confidence": round(self.confidence, 4),
            "status": self.status,
            "candidates": [c.to_dict() for c in self.candidates],
            "sample_values": self.sample_values[:5],
            "reason": self.reason,
        }


@dataclass
class ColumnMappingResult:
    domain: BusinessDomain
    mappings: List[ColumnMappingItem] = field(default_factory=list)
    field_to_column: Dict[str, str] = field(default_factory=dict)
    ambiguous_columns: List[ColumnMappingItem] = field(default_factory=list)
    unmapped_columns: List[str] = field(default_factory=list)
    missing_required_fields: List[str] = field(default_factory=list)
    missing_optional_fields: List[str] = field(default_factory=list)
    needs_confirmation: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "domain": self.domain.value,
            "mappings": [m.to_dict() for m in self.mappings],
            "field_to_column": dict(self.field_to_column),
            "ambiguous_columns": [m.to_dict() for m in self.ambiguous_columns],
            "unmapped_columns": list(self.unmapped_columns),
            "missing_required_fields": list(self.missing_required_fields),
            "missing_optional_fields": list(self.missing_optional_fields),
            "needs_confirmation": self.needs_confirmation,
        }


def map_columns_for_domain(
    domain: BusinessDomain | str,
    *,
    profile: Optional[Dict[str, Any]] = None,
    df: Optional[pd.DataFrame] = None,
    overrides: Optional[Dict[str, Optional[str]]] = None,
) -> ColumnMappingResult:
    """Intelligently map dataset columns into canonical domain fields.

    ``overrides`` may map ``{source_column: canonical_field}`` (or ``None`` to
    explicitly leave a column unmapped).
    """
    domain_def = get_domain(domain)
    col_infos = _collect_column_infos(profile, df)
    overrides = overrides or {}

    items: List[ColumnMappingItem] = []
    # Keep track of best column per canonical field to avoid double-mapping
    best_per_field: Dict[str, Tuple[float, ColumnMappingItem]] = {}

    for info in col_infos:
        col_name = info["name"]
        col_class = info["column_class"]
        samples = info["sample_values"]
        stats = info["statistics"]

        # 1. Explicit user override wins unconditionally
        if col_name in overrides:
            target_field = overrides[col_name]
            if not target_field:
                items.append(
                    ColumnMappingItem(
                        source_column=col_name,
                        canonical_field=None,
                        display_name=None,
                        data_type=col_class,
                        confidence=1.0,
                        status="unmapped",
                        sample_values=samples,
                        reason="Explicitly unmapped by user.",
                    )
                )
                continue
            fdef = domain_def.fields.get(target_field)
            item = ColumnMappingItem(
                source_column=col_name,
                canonical_field=target_field,
                display_name=fdef.display_name if fdef else target_field,
                data_type=fdef.data_type if fdef else col_class,
                confidence=1.0,
                status="confirmed",
                sample_values=samples,
                reason="Confirmed by user mapping.",
            )
            items.append(item)
            best_per_field[target_field] = (2.0, item)
            continue

        # 2. Score every canonical field in the domain
        candidates = _score_column_against_fields(
            col_name=col_name,
            col_class=col_class,
            samples=samples,
            stats=stats,
            domain_def=domain_def,
        )

        if not candidates:
            items.append(
                ColumnMappingItem(
                    source_column=col_name,
                    canonical_field=None,
                    display_name=None,
                    data_type=col_class,
                    confidence=0.0,
                    status="unmapped",
                    sample_values=samples,
                    reason="No reliable match found for this domain.",
                )
            )
            continue

        top = candidates[0]
        second = candidates[1] if len(candidates) > 1 else None
        # Ambiguous = a weak match, or two fields scoring nearly the same. A
        # single clear candidate (e.g. a column literally called "date") is not.
        is_ambiguous = (
            top.confidence < 0.6
            or (second is not None and top.confidence < 0.78)
            or (second is not None and (top.confidence - second.confidence) < 0.08)
        )
        status = "ambiguous" if is_ambiguous else "mapped"
        fdef = domain_def.fields[top.canonical_field]

        item = ColumnMappingItem(
            source_column=col_name,
            canonical_field=top.canonical_field,
            display_name=fdef.display_name,
            data_type=fdef.data_type,
            confidence=top.confidence,
            status=status,
            candidates=candidates[:3],
            sample_values=samples,
            reason=top.reason,
        )
        items.append(item)

        existing = best_per_field.get(top.canonical_field)
        if existing is None or top.confidence > existing[0]:
            best_per_field[top.canonical_field] = (top.confidence, item)

    # Resolve collisions where multiple columns mapped to the same canonical field
    winning_cols = {item.source_column for _score, item in best_per_field.values()}
    field_to_column: Dict[str, str] = {}
    for fid, (_score, item) in best_per_field.items():
        if item.canonical_field:
            field_to_column[fid] = item.source_column

    ambiguous_columns: List[ColumnMappingItem] = []
    unmapped_columns: List[str] = []
    for item in items:
        if item.canonical_field and item.source_column not in winning_cols:
            # Lost collision to a higher-confidence column -> mark ambiguous/unmapped
            item.status = "ambiguous"
            item.reason = (
                f"Secondary candidate for {item.display_name}; another column had higher confidence."
            )
        if item.status == "ambiguous":
            ambiguous_columns.append(item)
        elif item.status == "unmapped":
            unmapped_columns.append(item.source_column)

    missing_required = [f for f in domain_def.required_fields if f not in field_to_column]
    missing_optional = [f for f in domain_def.optional_fields if f not in field_to_column]

    return ColumnMappingResult(
        domain=domain_def.domain_id,
        mappings=items,
        field_to_column=field_to_column,
        ambiguous_columns=ambiguous_columns,
        unmapped_columns=unmapped_columns,
        missing_required_fields=missing_required,
        missing_optional_fields=missing_optional,
        needs_confirmation=len(ambiguous_columns) > 0,
    )


def _collect_column_infos(
    profile: Optional[Dict[str, Any]], df: Optional[pd.DataFrame]
) -> List[Dict[str, Any]]:
    if profile and profile.get("column_profiles"):
        out = []
        for c in profile["column_profiles"]:
            if not isinstance(c, dict) or not c.get("name"):
                continue
            out.append(
                {
                    "name": c["name"],
                    "column_class": c.get("column_class") or "unknown",
                    "sample_values": c.get("sample_values") or [],
                    "statistics": c.get("statistics") or {},
                }
            )
        return out

    if df is not None:
        out = []
        for col in df.columns:
            s = df[col]
            is_num = pd.api.types.is_numeric_dtype(s)
            is_dt = pd.api.types.is_datetime64_any_dtype(s)
            col_class = "numerical" if is_num else ("datetime" if is_dt else "categorical")
            non_null = s.dropna()
            samples = non_null.head(5).tolist()
            stats: Dict[str, Any] = {}
            if is_num and not non_null.empty:
                stats = {
                    "min": float(non_null.min()),
                    "max": float(non_null.max()),
                    "mean": float(non_null.mean()),
                }
            out.append(
                {
                    "name": str(col),
                    "column_class": col_class,
                    "sample_values": samples,
                    "statistics": stats,
                }
            )
        return out
    return []


def _score_column_against_fields(
    *,
    col_name: str,
    col_class: str,
    samples: List[Any],
    stats: Dict[str, Any],
    domain_def: DomainDefinition,
) -> List[MappingCandidate]:
    padded = f" {col_name} "
    candidates: List[MappingCandidate] = []

    for fid, fdef in domain_def.fields.items():
        # Type compatibility guard: never map a non-numeric column to a numeric/currency/count field
        # unless it's a date or text field
        if fdef.data_type in ("currency", "count", "percent", "area", "ratio"):
            if col_class not in ("numerical", "unknown"):
                continue
        if fdef.data_type == "text" and col_class == "numerical":
            continue

        if any(p.search(padded) for p in fdef.exclude):
            continue

        best_len = 0
        for pat in fdef.patterns:
            m = pat.search(padded)
            if m:
                best_len = max(best_len, len(m.group(0).strip()))

        if best_len == 0:
            continue

        # Base confidence from pattern specificity
        conf = min(0.95, 0.62 + best_len * 0.025)
        reasons = [f"name matched '{fdef.display_name}'"]

        # Data-type & sample-value sanity boost/penalty
        if col_class in fdef.expected_classes:
            conf = min(0.99, conf + 0.04)
            reasons.append(f"type '{col_class}' matches")

        if fdef.data_type == "percent" and stats:
            max_v = stats.get("max")
            min_v = stats.get("min")
            if isinstance(max_v, (int, float)) and isinstance(min_v, (int, float)):
                if 0 <= min_v and max_v <= 100:
                    conf = min(0.99, conf + 0.04)
                    reasons.append("values within 0-100%")
                elif max_v > 1000:
                    conf -= 0.25
                    reasons.append("values > 1000 unlikely to be percentage")

        # Exact normalized match gets top priority
        norm_col = col_name.strip().lower().replace("-", "_").replace(" ", "_")
        if norm_col == fid or norm_col == fdef.display_name.lower().replace(" ", "_"):
            conf = max(conf, 0.98)

        if conf >= 0.55:
            candidates.append(
                MappingCandidate(
                    canonical_field=fid,
                    display_name=fdef.display_name,
                    confidence=round(conf, 4),
                    reason="; ".join(reasons),
                )
            )

    candidates.sort(key=lambda c: c.confidence, reverse=True)
    return candidates
