"""HTTP API for Phase 3 — Financial Intelligence Analysis.

Three analysis modes are exposed after Phase 2 profiling completes:

    POST /api/v1/analysis/self
    POST /api/v1/analysis/merger
    POST /api/v1/analysis/benchmark

There is also a metadata endpoint the frontend uses to render the
"What do you want to analyze?" selection screen:

    GET  /api/v1/analysis/options

Each mode is a **selection**, not an automatic pipeline: only the requested
analyzer runs. The heavy lifting lives in ``app.analysis.*`` — this file is a
thin translation layer between JSON payloads and the analyzer functions.

Every ``AnalysisError`` (see ``app.analysis.exceptions``) inherits from
``IngestionError`` so the existing global FastAPI exception handler already
serializes them into the standard ``{"success": false, "error": {...}}``
error envelope.

Response contract for the three analyze endpoints: the response body IS the
JSON-safe ``AnalysisResult.to_dict()`` (flat — no wrapping envelope) so
``body["mode"]``, ``body["primary_entity"]``, ``body["gaps"]``, etc. are
directly readable. This is what the frontend and tests expect.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.analysis.benchmark_analyzer import run_benchmark_analysis
from app.analysis.merger_analyzer import run_merger_analysis
from app.analysis.self_analyzer import run_self_analysis
from app.analysis.types import AnalysisMode
from app.api.auth import get_optional_user_id
from app.api.schemas import AnalysisPayload, InvestmentParams
from app.analysis.exceptions import AnalysisError
from app.utils.logging import get_logger

log = get_logger(__name__)


# ============================================================================
# Request bodies
# ============================================================================
class SelfAnalysisRequest(BaseModel):
    """Body for POST /analysis/self."""

    dataset_id: str = Field(..., description="Phase 2-profiled dataset id")
    display_name: Optional[str] = Field(
        default=None,
        description="User-friendly label for the entity (e.g. 'Our Company')",
        max_length=200,
    )
    business_domain: Optional[str] = Field(
        default=None,
        description="Selected business domain (e.g. 'real_estate', 'retail', 'manufacturing')",
    )
    business_subcategory: Optional[str] = Field(
        default=None,
        description="Selected business subcategory (e.g. 'residential_builder')",
    )
    mapping_overrides: Optional[Dict[str, Optional[str]]] = Field(
        default=None,
        description="Optional column-mapping overrides {source_column: canonical_field}",
    )
    investment_params: Optional[InvestmentParams] = Field(
        default=None,
        description="Optional proposed investment parameters for NPV/IRR/ROI evaluation",
    )


class DomainDetectRequest(BaseModel):
    dataset_id: Optional[str] = None
    column_names: Optional[List[str]] = None
    filename: Optional[str] = None


class ScenarioRequest(BaseModel):
    dataset_id: str
    business_domain: Optional[str] = None
    scenario_name: str = "Custom What-If Scenario"
    construction_cost_change_pct: float = 0.0
    selling_price_change_pct: float = 0.0
    sales_velocity_change_pct: float = 0.0
    interest_rate_delta_pct: float = 0.0
    delay_months: int = Field(default=0, ge=0, le=120)
    additional_land_cost: float = Field(default=0.0, ge=0.0)


class InvestmentEvaluationRequest(BaseModel):
    dataset_id: str
    business_domain: Optional[str] = None
    proposed_investment: Optional[float] = None
    proposed_land_cost: Optional[float] = None
    proposed_construction_cost: Optional[float] = None
    expected_selling_revenue: Optional[float] = None
    discount_rate_pct: Optional[float] = None
    cash_flow_schedule: Optional[List[float]] = None


class MergerAnalysisRequest(BaseModel):
    """Body for POST /analysis/merger."""

    primary_dataset_id: str = Field(..., description="Our company dataset")
    secondary_dataset_id: str = Field(..., description="Other company dataset")
    deal_type: Optional[Literal["merger", "acquisition", "partnership"]] = None
    primary_display_name: Optional[str] = Field(default=None, max_length=200)
    secondary_display_name: Optional[str] = Field(default=None, max_length=200)
    business_domain: Optional[str] = Field(
        default=None,
        description="Selected business domain applied uniformly to both companies",
    )
    business_subcategory: Optional[str] = Field(default=None)
    primary_mapping_overrides: Optional[Dict[str, Optional[str]]] = Field(default=None)
    secondary_mapping_overrides: Optional[Dict[str, Optional[str]]] = Field(default=None)


class BenchmarkAnalysisRequest(BaseModel):
    """Body for POST /analysis/benchmark."""

    primary_dataset_id: str = Field(..., description="Our company dataset")
    competitor_dataset_id: str = Field(..., description="Competitor dataset")
    market_dataset_id: Optional[str] = Field(
        default=None,
        description="Optional market / industry benchmark dataset",
    )
    primary_display_name: Optional[str] = Field(default=None, max_length=200)
    competitor_display_name: Optional[str] = Field(default=None, max_length=200)
    market_display_name: Optional[str] = Field(default=None, max_length=200)
    business_domain: Optional[str] = Field(
        default=None,
        description="Selected business domain applied uniformly across company and competitor datasets",
    )
    business_subcategory: Optional[str] = Field(default=None)
    primary_mapping_overrides: Optional[Dict[str, Optional[str]]] = Field(default=None)
    competitor_mapping_overrides: Optional[Dict[str, Optional[str]]] = Field(default=None)
    market_mapping_overrides: Optional[Dict[str, Optional[str]]] = Field(default=None)
    additional_competitor_dataset_ids: Optional[List[str]] = Field(
        default=None,
        description="Optional extra competitor dataset IDs for multi-peer benchmarking",
    )


# ============================================================================
# Response models (advisory — the analyzer produces the actual payload)
# ============================================================================
class ModeDescriptor(BaseModel):
    """One row of the ``GET /analysis/options`` catalog.

    ``requires`` is a flat list of the datasets the user must provide. Items
    prefixed with ``optional:`` are optional; everything else is mandatory.
    A single field keeps the frontend rendering trivially simple — the
    picker just shows the list as-is.
    """

    mode: str                                  # matches AnalysisMode.value
    title: str
    description: str
    requires: List[str]                        # human-readable dataset labels


class ModeCatalog(BaseModel):
    """Envelope for the options endpoint."""

    modes: List[ModeDescriptor]


# ============================================================================
# Router
# ============================================================================
router_analysis = APIRouter(prefix="/analysis", tags=["analysis"])


# ----------------------------------------------------------------------------
# Metadata: available modes (drives the selection screen)
# ----------------------------------------------------------------------------
@router_analysis.get(
    "/options",
    response_model=ModeCatalog,
    summary="List the available Phase 3 analysis modes and their requirements",
)
async def list_options() -> ModeCatalog:
    return ModeCatalog(
        modes=[
            ModeDescriptor(
                mode=AnalysisMode.SELF_ANALYSIS.value,
                title="Self Financial Analysis",
                description=(
                    "Understand your company's financial health, performance, "
                    "risks, and opportunities using the dataset you just uploaded."
                ),
                requires=["Your Company"],
            ),
            ModeDescriptor(
                mode=AnalysisMode.MERGER_PARTNERSHIP_ANALYSIS.value,
                title="Merger / Partnership Analysis",
                description=(
                    "Analyze the potential financial impact of combining with "
                    "another company. Upload a second dataset for the other party."
                ),
                requires=["Your Company", "Other Company"],
            ),
            ModeDescriptor(
                mode=AnalysisMode.COMPETITOR_MARKET_BENCHMARK.value,
                title="Competitor & Market Benchmarking",
                description=(
                    "Compare your financial performance with a competitor and, "
                    "optionally, a market / industry benchmark."
                ),
                requires=[
                    "Your Company",
                    "Competitor",
                    "optional:Market / Industry Benchmark",
                ],
            ),
        ]
    )


# ----------------------------------------------------------------------------
# Self Financial Analysis
# ----------------------------------------------------------------------------
@router_analysis.post(
    "/self",
    status_code=status.HTTP_200_OK,
    summary="Run Self Financial Analysis on a single Phase 2-profiled dataset",
)
async def analyze_self(
    payload: SelfAnalysisRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
) -> Dict[str, Any]:
    log.info(
        "analysis_self_requested",
        dataset_id=payload.dataset_id,
        display_name=payload.display_name,
        business_domain=payload.business_domain,
    )
    result = await run_in_threadpool(
        run_self_analysis,
        payload.dataset_id,
        display_name=payload.display_name,
        user_id=user_id,
        business_domain=payload.business_domain,
        business_subcategory=payload.business_subcategory,
        mapping_overrides=payload.mapping_overrides,
        investment_params=payload.investment_params.as_dict() if payload.investment_params else None,
    )
    return result.to_dict()


# ----------------------------------------------------------------------------
# Solutions for weaknesses & risks
# ----------------------------------------------------------------------------
class SolutionsRequest(BaseModel):
    analysis: AnalysisPayload = Field(..., description="AnalysisResult returned by /analysis/self|merger|benchmark")


@router_analysis.post(
    "/solutions",
    status_code=status.HTTP_200_OK,
    summary="Explained, simulated and compared solution options for every weakness and risk",
)
async def analysis_solutions(payload: SolutionsRequest) -> Dict[str, Any]:
    from app.analysis.solution_planner import build_solution_plans

    return await run_in_threadpool(build_solution_plans, payload.analysis.as_dict())


# ----------------------------------------------------------------------------
# Domain catalog, detection, deep domain analysis, scenarios, investment
# ----------------------------------------------------------------------------
@router_analysis.get(
    "/domains",
    summary="List all supported business domains, subcategories, fields, and KPIs",
)
async def get_domains_catalog() -> Dict[str, Any]:
    from app.analysis.domain_registry import list_domains

    return {"domains": list_domains()}


def _column_samples(df: Any, per_column: int = 5) -> Dict[str, List[Any]]:
    """First few non-null values of every column (runs in the threadpool)."""
    return {str(c): df[c].dropna().head(per_column).tolist() for c in df.columns}


@router_analysis.post(
    "/domains/detect",
    summary="Auto-detect the likely business domain for a dataset or column list",
)
async def detect_domain_endpoint(
    payload: DomainDetectRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
) -> Dict[str, Any]:
    from app.analysis.dataset_loader import load_dataset_bundle
    from app.analysis.domain_detector import detect_business_domain

    cols = list(payload.column_names or [])
    fname = payload.filename
    samples: Dict[str, List[Any]] = {}
    if payload.dataset_id:
        row, df = await run_in_threadpool(load_dataset_bundle, payload.dataset_id, user_id=user_id)
        fname = fname or row.get("original_filename")
        profile = row.get("profile") or {}
        if not cols:
            cols = [
                c.get("name")
                for c in (profile.get("column_profiles") or [])
                if isinstance(c, dict) and c.get("name")
            ]
        if df is not None and not df.empty:
            samples = await run_in_threadpool(_column_samples, df)
    detection = await run_in_threadpool(detect_business_domain, cols, filename=fname, sample_values=samples)
    return detection.to_dict()


@router_analysis.post(
    "/domain",
    summary="Run full domain-specific financial intelligence analysis",
)
async def analyze_domain_endpoint(
    payload: SelfAnalysisRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
) -> Dict[str, Any]:
    from app.analysis.dataset_loader import data_load_warnings, load_dataset_bundle
    from app.analysis.domain_detector import detect_business_domain
    from app.analysis.domain_registry import normalize_domain_id
    from app.analysis.domains.factory import get_domain_analyzer

    row, df = await run_in_threadpool(load_dataset_bundle, payload.dataset_id, user_id=user_id)
    profile = row.get("profile") or {}
    meta = row.get("metadata") or {}
    domain = normalize_domain_id(payload.business_domain) or normalize_domain_id(meta.get("business_domain"))
    if domain is None:
        cols = [c.get("name") for c in (profile.get("column_profiles") or []) if isinstance(c, dict) and c.get("name")]
        domain = (await run_in_threadpool(detect_business_domain, cols, filename=row.get("original_filename"))).suggested_domain
    sub = payload.business_subcategory or meta.get("business_subcategory")
    overrides = payload.mapping_overrides if payload.mapping_overrides is not None else meta.get("column_mapping")

    analyzer = get_domain_analyzer(domain)
    res = await run_in_threadpool(
        analyzer.analyze,
        profile=profile,
        df=df,
        subcategory=sub,
        mapping_overrides=overrides,
        investment_params=payload.investment_params.as_dict() if payload.investment_params else None,
    )
    out = res.to_dict()
    out["warnings"] = data_load_warnings(row) + list(out.get("warnings") or [])
    return out


@router_analysis.post(
    "/scenario",
    summary="Run what-if financial stress test / scenario simulation",
)
async def run_scenario_endpoint(
    payload: ScenarioRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
) -> Dict[str, Any]:
    from app.analysis.dataset_loader import load_dataset_bundle
    from app.analysis.domain_detector import detect_business_domain
    from app.analysis.domain_registry import normalize_domain_id
    from app.analysis.domains.factory import get_domain_analyzer
    from app.analysis.scenario_engine import ScenarioParameters, run_scenario

    row, df = await run_in_threadpool(load_dataset_bundle, payload.dataset_id, user_id=user_id)
    profile = row.get("profile") or {}
    meta = row.get("metadata") or {}
    domain = normalize_domain_id(payload.business_domain) or normalize_domain_id(meta.get("business_domain"))
    if domain is None:
        cols = [c.get("name") for c in (profile.get("column_profiles") or []) if isinstance(c, dict) and c.get("name")]
        domain = (await run_in_threadpool(detect_business_domain, cols, filename=row.get("original_filename"))).suggested_domain

    domain_res = await run_in_threadpool(
        get_domain_analyzer(domain).analyze,
        profile=profile,
        df=df,
        subcategory=meta.get("business_subcategory"),
        mapping_overrides=meta.get("column_mapping"),
    )
    prof = domain_res.profitability
    derived = {
        "net_profit": prof.net_profit if prof else None,
        "total_expenses": prof.total_expenses if prof else None,
        "investment_base": domain_res.extraction.values.get("equity") or (prof.total_expenses if prof else None),
    }
    outcome = await run_in_threadpool(
        run_scenario,
        domain,
        values=domain_res.extraction.values,
        derived=derived,
        params=ScenarioParameters(
            name=payload.scenario_name,
            construction_cost_change_pct=payload.construction_cost_change_pct,
            selling_price_change_pct=payload.selling_price_change_pct,
            sales_velocity_change_pct=payload.sales_velocity_change_pct,
            interest_rate_delta_pct=payload.interest_rate_delta_pct,
            delay_months=payload.delay_months,
            additional_land_cost=payload.additional_land_cost,
        ),
    )
    return outcome.to_dict()


@router_analysis.post(
    "/investment",
    summary="Evaluate capital investment / expansion / land acquisition decision",
)
async def evaluate_investment_endpoint(
    payload: InvestmentEvaluationRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
) -> Dict[str, Any]:
    from app.analysis.dataset_loader import load_dataset_bundle
    from app.analysis.domain_detector import detect_business_domain
    from app.analysis.domain_registry import normalize_domain_id
    from app.analysis.domains.factory import get_domain_analyzer

    row, df = await run_in_threadpool(load_dataset_bundle, payload.dataset_id, user_id=user_id)
    profile = row.get("profile") or {}
    meta = row.get("metadata") or {}
    domain = normalize_domain_id(payload.business_domain) or normalize_domain_id(meta.get("business_domain"))
    if domain is None:
        cols = [c.get("name") for c in (profile.get("column_profiles") or []) if isinstance(c, dict) and c.get("name")]
        domain = (await run_in_threadpool(detect_business_domain, cols, filename=row.get("original_filename"))).suggested_domain

    domain_res = await run_in_threadpool(
        get_domain_analyzer(domain).analyze,
        profile=profile,
        df=df,
        subcategory=meta.get("business_subcategory"),
        mapping_overrides=meta.get("column_mapping"),
        investment_params={
            "proposed_investment": payload.proposed_investment,
            "proposed_land_cost": payload.proposed_land_cost,
            "proposed_construction_cost": payload.proposed_construction_cost,
            "expected_selling_revenue": payload.expected_selling_revenue,
            "discount_rate_pct": payload.discount_rate_pct,
            "cash_flow_schedule": payload.cash_flow_schedule,
        },
    )
    if domain_res.investment_evaluation is None:
        # Was an `assert` (stripped under `python -O`, and a 500 otherwise).
        raise AnalysisError(
            "Investment evaluation isn't available for this dataset's business domain. "
            "Choose a domain that supports it, or add revenue and cost columns.",
            code="INVESTMENT_NOT_AVAILABLE",
            http_status=422,
        )
    return domain_res.investment_evaluation.to_dict()


# ----------------------------------------------------------------------------
# Merger / Partnership
# ----------------------------------------------------------------------------
@router_analysis.post(
    "/merger",
    status_code=status.HTTP_200_OK,
    summary="Run Merger / Partnership Analysis on two Phase 2-profiled datasets",
)
async def analyze_merger(
    payload: MergerAnalysisRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
) -> Dict[str, Any]:
    log.info(
        "analysis_merger_requested",
        primary=payload.primary_dataset_id,
        secondary=payload.secondary_dataset_id,
        deal_type=payload.deal_type,
        business_domain=payload.business_domain,
    )
    result = await run_in_threadpool(
        run_merger_analysis,
        payload.primary_dataset_id,
        payload.secondary_dataset_id,
        deal_type=payload.deal_type,
        primary_display_name=payload.primary_display_name,
        secondary_display_name=payload.secondary_display_name,
        user_id=user_id,
        business_domain=payload.business_domain,
        business_subcategory=payload.business_subcategory,
        primary_mapping_overrides=payload.primary_mapping_overrides,
        secondary_mapping_overrides=payload.secondary_mapping_overrides,
    )
    return result.to_dict()


# ----------------------------------------------------------------------------
# Competitor & Market Benchmarking
# ----------------------------------------------------------------------------
@router_analysis.post(
    "/benchmark",
    status_code=status.HTTP_200_OK,
    summary="Run Competitor & Market Benchmarking",
)
async def analyze_benchmark(
    payload: BenchmarkAnalysisRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
) -> Dict[str, Any]:
    log.info(
        "analysis_benchmark_requested",
        primary=payload.primary_dataset_id,
        competitor=payload.competitor_dataset_id,
        market=payload.market_dataset_id,
        business_domain=payload.business_domain,
    )
    result = await run_in_threadpool(
        run_benchmark_analysis,
        payload.primary_dataset_id,
        payload.competitor_dataset_id,
        market_dataset_id=payload.market_dataset_id,
        primary_display_name=payload.primary_display_name,
        competitor_display_name=payload.competitor_display_name,
        market_display_name=payload.market_display_name,
        user_id=user_id,
        business_domain=payload.business_domain,
        business_subcategory=payload.business_subcategory,
        primary_mapping_overrides=payload.primary_mapping_overrides,
        competitor_mapping_overrides=payload.competitor_mapping_overrides,
        market_mapping_overrides=payload.market_mapping_overrides,
        additional_competitor_dataset_ids=payload.additional_competitor_dataset_ids,
    )
    return result.to_dict()
