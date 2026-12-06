"""ChatContext builder.

We pull every piece of analytical evidence the chatbot could possibly need
before touching the query engine, and cache it per
(mode, primary_id, secondary_id, market_id). That way a follow-up question
in the same session doesn't re-run profiling, extraction, or analysis.

We deliberately reuse the existing Phase 3 building blocks:
  * ``dataset_loader.load_dataset_bundle`` — reads Supabase row + optional
    DataFrame from storage
  * ``metric_extractor.extract_metrics`` — canonical metrics from a profile
  * ``ratio_engine.compute_ratios`` — derived ratios from a value map
  * ``trend_analyzer.analyze_trends`` — period-series growth
  * ``run_self_analysis / run_merger_analysis / run_benchmark_analysis`` —
    the assembled AnalysisResult with health / insights / gaps / risks
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import pandas as pd

from app.analysis.benchmark_analyzer import run_benchmark_analysis
from app.analysis.dataset_loader import load_dataset_bundle
from app.analysis.merger_analyzer import run_merger_analysis
from app.analysis.metric_extractor import ExtractionResult, extract_metrics
from app.analysis.ratio_engine import compute_ratios
from app.analysis.self_analyzer import run_self_analysis
from app.analysis.trend_analyzer import TrendResult, analyze_trends
from app.analysis.types import (
    AnalysisMode,
    AnalysisResult,
    LabeledMetric,
    MetricId,
)
from app.chatbot.exceptions import ChatbotError
from app.utils.logging import get_logger


log = get_logger(__name__)


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------
_CACHE_TTL_SECONDS = 15 * 60


@dataclass
class _CacheEntry:
    context: "ChatContext"
    expires_at: float


class _ContextCache:
    def __init__(self) -> None:
        self._entries: Dict[str, _CacheEntry] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Optional["ChatContext"]:
        with self._lock:
            entry = self._entries.get(key)
            if not entry:
                return None
            if entry.expires_at < time.time():
                self._entries.pop(key, None)
                return None
            return entry.context

    def set(self, key: str, ctx: "ChatContext") -> None:
        with self._lock:
            self._entries[key] = _CacheEntry(
                context=ctx, expires_at=time.time() + _CACHE_TTL_SECONDS
            )

    def invalidate(self, dataset_id: str) -> int:
        """Drop every entry built from ``dataset_id`` (as primary, secondary or market)."""
        dropped = 0
        with self._lock:
            for key in list(self._entries):
                # key = user|mode|primary|secondary|market|domain (see _cache_key)
                if dataset_id in key.split("|")[2:5]:
                    self._entries.pop(key, None)
                    dropped += 1
        return dropped

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


_cache = _ContextCache()


def clear_context_cache() -> None:
    """Test helper to reset the cache between runs."""
    _cache.clear()


def invalidate_context_cache(dataset_id: str) -> int:
    """Forget chat contexts built from ``dataset_id``; returns how many."""
    return _cache.invalidate(dataset_id)


# ---------------------------------------------------------------------------
# ChatContext
# ---------------------------------------------------------------------------
@dataclass
class EntityContext:
    """One dataset's analytical view, minus the ``AnalysisResult`` wrapper."""

    dataset_id: str
    display_name: str
    profile: Dict[str, Any] = field(default_factory=dict)
    extraction: Optional[ExtractionResult] = None
    ratios: List[LabeledMetric] = field(default_factory=list)
    trends: Dict[MetricId, TrendResult] = field(default_factory=dict)
    df: Optional[pd.DataFrame] = None
    date_column: Optional[str] = None
    row: Dict[str, Any] = field(default_factory=dict)

    def has_data(self) -> bool:
        return bool(self.extraction and self.extraction.metrics)


@dataclass
class ChatContext:
    """Everything the query engine needs to answer a question.

    Fields not applicable to the current mode are simply ``None``.
    """

    analysis_mode: AnalysisMode
    primary: EntityContext
    secondary: Optional[EntityContext] = None
    market: Optional[EntityContext] = None
    analysis_result: Optional[AnalysisResult] = None      # cached full Phase 3 output
    business_domain: Optional[str] = None
    business_subcategory: Optional[str] = None
    domain_analysis: Optional[Dict[str, Any]] = None
    warnings: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Public builders
# ---------------------------------------------------------------------------
def build_context(
    *,
    analysis_mode: str,
    dataset_id: str,
    secondary_dataset_id: Optional[str] = None,
    market_dataset_id: Optional[str] = None,
    primary_display_name: Optional[str] = None,
    secondary_display_name: Optional[str] = None,
    market_display_name: Optional[str] = None,
    business_domain: Optional[str] = None,
    force_refresh: bool = False,
    user_id: Optional[str] = None,
) -> ChatContext:
    """Return a ``ChatContext`` for the requested (mode, dataset) combination.

    Uses an in-process cache. Set ``force_refresh=True`` to bust it.
    """
    mode = _normalise_mode(analysis_mode)
    key = _cache_key(mode, dataset_id, secondary_dataset_id, market_dataset_id, business_domain, user_id)
    if not force_refresh:
        cached = _cache.get(key)
        if cached:
            log.info("chatbot_context_cache_hit", key=key)
            return cached

    log.info(
        "chatbot_context_build",
        mode=mode.value,
        primary=dataset_id,
        secondary=secondary_dataset_id,
        market=market_dataset_id,
        business_domain=business_domain,
    )

    primary_entity = _build_entity_context(dataset_id, primary_display_name, user_id)
    secondary_entity: Optional[EntityContext] = None
    market_entity: Optional[EntityContext] = None
    analysis_result: Optional[AnalysisResult] = None
    warnings: List[str] = []

    if mode == AnalysisMode.MERGER_PARTNERSHIP_ANALYSIS:
        if not secondary_dataset_id:
            raise ChatbotError(
                "Merger mode requires a secondary dataset. Provide "
                "'secondary_dataset_id'.",
                code="MISSING_SECONDARY_DATASET",
            )
        secondary_entity = _build_entity_context(secondary_dataset_id, secondary_display_name, user_id)
        try:
            analysis_result = run_merger_analysis(
                dataset_id,
                secondary_dataset_id,
                primary_display_name=primary_display_name or primary_entity.display_name,
                secondary_display_name=secondary_display_name or secondary_entity.display_name,
                business_domain=business_domain,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("chatbot_merger_analysis_failed_soft", error=str(exc))
            warnings.append("The merger analysis could not be assembled for this pair of datasets.")

    elif mode == AnalysisMode.COMPETITOR_MARKET_BENCHMARK:
        if not secondary_dataset_id:
            raise ChatbotError(
                "Competitor benchmark mode requires a competitor dataset. "
                "Provide 'secondary_dataset_id'.",
                code="MISSING_COMPETITOR_DATASET",
            )
        secondary_entity = _build_entity_context(secondary_dataset_id, secondary_display_name, user_id)
        if market_dataset_id:
            market_entity = _build_entity_context(market_dataset_id, market_display_name, user_id)
        try:
            analysis_result = run_benchmark_analysis(
                dataset_id,
                secondary_dataset_id,
                market_dataset_id=market_dataset_id,
                primary_display_name=primary_display_name or primary_entity.display_name,
                competitor_display_name=secondary_display_name or secondary_entity.display_name,
                market_display_name=market_display_name
                or (market_entity.display_name if market_entity else None),
                business_domain=business_domain,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("chatbot_benchmark_analysis_failed_soft", error=str(exc))
            warnings.append("The benchmark analysis could not be assembled for these datasets.")

    else:
        # Self analysis
        try:
            analysis_result = run_self_analysis(
                dataset_id,
                display_name=primary_display_name or primary_entity.display_name,
                business_domain=business_domain,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("chatbot_self_analysis_failed_soft", error=str(exc))
            warnings.append("The self analysis could not be assembled for this dataset.")

    meta = primary_entity.row.get("metadata") or {}
    eff_domain = business_domain or meta.get("business_domain")
    eff_sub = meta.get("business_subcategory")
    domain_analysis = analysis_result.domain_analysis if analysis_result else None
    if not domain_analysis and primary_entity.profile:
        try:
            from app.analysis.domain_detector import detect_business_domain
            from app.analysis.domain_registry import normalize_domain_id
            from app.analysis.domains.factory import get_domain_analyzer

            d_norm = normalize_domain_id(eff_domain)
            if d_norm is None:
                cols = [c.get("name") for c in (primary_entity.profile.get("column_profiles") or []) if isinstance(c, dict) and c.get("name")]
                d_norm = detect_business_domain(cols, filename=primary_entity.display_name).suggested_domain
            eff_domain = d_norm.value
            domain_analysis = get_domain_analyzer(d_norm).analyze(
                profile=primary_entity.profile,
                df=primary_entity.df,
                subcategory=eff_sub,
                mapping_overrides=meta.get("column_mapping"),
            ).to_dict()
        except Exception as exc:  # noqa: BLE001
            log.warning("chatbot_domain_analysis_soft_fail", error=str(exc))
    if domain_analysis:
        if not eff_domain:
            eff_domain = domain_analysis.get("domain")
        if not eff_sub:
            eff_sub = domain_analysis.get("subcategory")

    ctx = ChatContext(
        analysis_mode=mode,
        primary=primary_entity,
        secondary=secondary_entity,
        market=market_entity,
        analysis_result=analysis_result,
        business_domain=eff_domain,
        business_subcategory=eff_sub,
        domain_analysis=domain_analysis,
        warnings=warnings,
    )
    _cache.set(key, ctx)
    return ctx


# ---------------------------------------------------------------------------
# Per-entity build
# ---------------------------------------------------------------------------
def _build_entity_context(
    dataset_id: str, display_name: Optional[str] = None, user_id: Optional[str] = None
) -> EntityContext:
    row, df = load_dataset_bundle(dataset_id, user_id=user_id)
    profile = row.get("profile") or {}
    label = display_name or row.get("original_filename") or dataset_id

    extraction = extract_metrics(profile, df=df)
    ratios = compute_ratios(extraction.value_map, extraction.annual) if extraction.value_map else []

    date_column = _find_date_column(profile)
    numerical_names = _numerical_column_names(profile)
    trends: Dict[MetricId, TrendResult] = {}
    if df is not None and date_column:
        try:
            trends = analyze_trends(df, date_column, numerical_names)
        except Exception as exc:  # noqa: BLE001
            log.warning("chatbot_trend_soft_failure", dataset_id=dataset_id, error=str(exc))

    return EntityContext(
        dataset_id=dataset_id,
        display_name=label,
        profile=profile,
        extraction=extraction,
        ratios=ratios,
        trends=trends,
        df=df,
        date_column=date_column,
        row=row,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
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


def _cache_key(
    mode: AnalysisMode,
    primary: str,
    secondary: Optional[str],
    market: Optional[str],
    business_domain: Optional[str] = None,
    user_id: Optional[str] = None,
) -> str:
    return f"{user_id or ''}|{mode.value}|{primary}|{secondary or ''}|{market or ''}|{business_domain or ''}"


def _normalise_mode(value: Optional[str]) -> AnalysisMode:
    if value is None:
        return AnalysisMode.SELF_ANALYSIS
    if isinstance(value, AnalysisMode):
        return value
    try:
        return AnalysisMode(value)
    except ValueError:
        raise ChatbotError(
            f"Unknown analysis mode: {value}",
            code="UNKNOWN_ANALYSIS_MODE",
        )
