"""HTTP API for the AI analyst agents.

    GET  /api/v1/ai/status    -> is the AI analyst configured, which models
    POST /api/v1/ai/explain   -> analyst briefing for an analysis result

The frontend sends the analysis result it already has (so nothing is
recomputed); the datasets it refers to are loaded server-side with the
usual ownership checks, giving the agents the raw structure and samples.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.ai_analyst import agents
from app.ai_analyst.groq_client import AIUnavailableError
from app.analysis.dataset_loader import load_dataset_bundle
from app.api.auth import get_optional_user_id
from app.utils.errors import redact
from app.api.schemas import AnalysisPayload
from app.config.settings import get_settings
from app.utils.logging import get_logger


log = get_logger(__name__)

router_ai = APIRouter(prefix="/ai", tags=["ai-analyst"])


class ExplainRequest(BaseModel):
    analysis: AnalysisPayload = Field(..., description="AnalysisResult returned by /analysis/self|merger|benchmark")
    refresh: bool = Field(default=False, description="Ignore the cache and regenerate the briefing")


_ROLES = {
    "self_analysis": (("primary_entity", "Primary"),),
    "merger_partnership_analysis": (("primary_entity", "Your company"), ("secondary_entity", "Partner / target")),
    "competitor_market_benchmark": (
        ("primary_entity", "Your company"),
        ("secondary_entity", "Competitor"),
        ("market_entity", "Market benchmark"),
    ),
}


@router_ai.get("/status", summary="Whether the Groq AI analyst is configured")
async def ai_status() -> Dict[str, Any]:
    s = get_settings()
    return {
        "enabled": s.groq_configured,
        "provider": "groq",
        "models": s.groq_models,
        "chat_enabled": s.groq_configured and s.ai_chat_enabled,
        "setup_hint": None if s.groq_configured else "Add GROQ_API_KEY=<your key> to backend/.env and restart the backend.",
    }


@router_ai.post("/explain", summary="Plain-language analyst briefing for an analysis result")
async def ai_explain(
    payload: ExplainRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
):
    analysis = payload.analysis.as_dict()
    mode = analysis.get("mode") or "self_analysis"

    datasets: List[Tuple[str, Dict[str, Any], Optional[pd.DataFrame]]] = []
    for key, role in _ROLES.get(mode, _ROLES["self_analysis"]):
        entity = analysis.get(key) or {}
        dataset_id = entity.get("entity_id")
        if not dataset_id:
            continue
        row, df = await run_in_threadpool(load_dataset_bundle, dataset_id, user_id=user_id)
        datasets.append((f"{role} ({entity.get('display_name') or row.get('original_filename')})", row, df))

    if not datasets:
        return _error(422, "AI_NO_DATASET", "The analysis does not reference a dataset to explain.")

    try:
        return await run_in_threadpool(agents.explain_analysis, analysis, datasets, refresh=payload.refresh)
    except AIUnavailableError as exc:
        status = 503 if exc.code in ("AI_NOT_CONFIGURED", "AI_REQUEST_FAILED", "AI_UNREACHABLE") else 502
        return _error(status, exc.code, redact(exc.message))


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"success": False, "error": {"code": code, "message": message}})
