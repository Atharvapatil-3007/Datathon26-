"""HTTP API for the ingestion pipeline.

Routes:

    POST   /api/v1/ingestion/upload      Upload a file
    POST   /api/v1/ingestion/sql         Ingest from an external SQL DB
    GET    /api/v1/datasets              List datasets
    GET    /api/v1/datasets/{id}         Fetch a single dataset record
    DELETE /api/v1/datasets/{id}         Delete a dataset (storage + row)
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.analysis.cache_invalidation import invalidate_dataset_caches
from app.api.auth import get_optional_user_id
from app.config.settings import Settings, get_settings
from app.ingestion.exceptions import DatasetNotFoundError, FileTooLargeError, IngestionError
from app.ingestion.manager import IngestionManager, get_ingestion_manager
from app.utils.logging import get_logger

log = get_logger(__name__)


# ============================================================================
# Pydantic response models (OpenAPI docs)
# ============================================================================
# `schema` shadows a deprecated BaseModel method in Pydantic v2, so we keep
# the Python attribute as `schema_` and use aliases so the wire format still
# reads/writes `"schema"` as the API spec requires.
class IngestionResponse(BaseModel):
    success: bool
    dataset_id: str
    filename: str
    format: str
    source_type: str
    rows: int
    columns: int
    column_names: List[str]
    schema_: Optional[Dict[str, Any]] = Field(
        default=None, alias="schema", serialization_alias="schema"
    )
    metadata: Dict[str, Any] = {}
    warnings: List[str] = []
    errors: List[str] = []
    status: str
    storage_path: Optional[str] = None
    duration_ms: int
    detection: Optional[Dict[str, Any]] = None
    profile: Optional[Dict[str, Any]] = None  # Phase 2 result (may be None on soft failure)

    model_config = {"populate_by_name": True, "extra": "ignore"}


class ProfileResponse(BaseModel):
    """Response for Phase 2 profile endpoints."""

    dataset_id: str
    profile: Optional[Dict[str, Any]] = None
    profiled_at: Optional[str] = None

    model_config = {"extra": "allow"}


class DatasetSummary(BaseModel):
    id: str
    filename: str
    original_filename: str
    source_type: str
    file_format: str
    mime_type: str
    file_size: int
    storage_path: Optional[str] = None
    row_count: Optional[int] = None
    column_count: Optional[int] = None
    status: str
    schema_: Optional[Dict[str, Any]] = Field(
        default=None, alias="schema", serialization_alias="schema"
    )
    metadata: Optional[Dict[str, Any]] = None
    warnings: List[str] = []
    errors: List[str] = []
    created_at: str
    updated_at: str
    user_id: Optional[str] = None

    model_config = {"populate_by_name": True, "extra": "allow"}


class SQLIngestRequest(BaseModel):
    connection_string: str = Field(
        ...,
        description="SQLAlchemy URL, e.g. postgresql+psycopg2://user:pass@host:5432/db",
    )
    query: Optional[str] = None
    table_name: Optional[str] = None
    row_limit: Optional[int] = Field(default=None, ge=1, le=1_000_000)
    business_domain: Optional[str] = Field(default=None, description="Selected business domain")
    business_subcategory: Optional[str] = Field(default=None, description="Selected business subcategory")


class DatasetDomainUpdateRequest(BaseModel):
    business_domain: str = Field(..., description="Selected business domain id")
    business_subcategory: Optional[str] = Field(default=None, description="Optional subcategory id")


class DatasetMappingUpdateRequest(BaseModel):
    overrides: Dict[str, Optional[str]] = Field(
        ...,
        description="Map of source_column -> canonical_field (or null to unmap)",
    )
    business_domain: Optional[str] = Field(
        default=None,
        description="Optional domain override when evaluating mapping",
    )


# ============================================================================
# Routers — keep upload and read paths separate for readability
# ============================================================================
router_ingestion = APIRouter(prefix="/ingestion", tags=["ingestion"])
router_datasets = APIRouter(prefix="/datasets", tags=["datasets"])


# ----------------------------------------------------------------------------
# Upload
# ----------------------------------------------------------------------------
@router_ingestion.post(
    "/upload",
    response_model=IngestionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a dataset file and ingest it",
)
async def upload_dataset(
    file: UploadFile = File(..., description="Dataset file to ingest"),
    sheet_name: Optional[str] = Form(default=None, description="Excel sheet to load"),
    table_name: Optional[str] = Form(default=None, description="SQLite table to load"),
    delimiter: Optional[str] = Form(default=None, description="Override CSV delimiter"),
    encoding: Optional[str] = Form(default=None, description="Override CSV encoding"),
    member: Optional[str] = Form(default=None, description="ZIP member filename"),
    business_domain: Optional[str] = Form(default=None, description="Selected business domain"),
    business_subcategory: Optional[str] = Form(default=None, description="Selected business subcategory"),
    user_id: Optional[str] = Depends(get_optional_user_id),
    settings: Settings = Depends(get_settings),
    manager: IngestionManager = Depends(get_ingestion_manager),
) -> IngestionResponse:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Upload is missing a filename")

    options: Dict[str, Any] = {}
    if sheet_name:
        options["sheet_name"] = sheet_name
    if table_name:
        options["table_name"] = table_name
    if delimiter:
        options["delimiter"] = delimiter
    if encoding:
        options["encoding"] = encoding
    if member:
        options["member"] = member
    if business_domain:
        options["business_domain"] = business_domain
    if business_subcategory:
        options["business_subcategory"] = business_subcategory

    temp_path = await _save_upload_to_temp(file, settings.max_upload_size_bytes)
    log.info(
        "upload_received",
        filename=file.filename,
        content_type=file.content_type,
        temp_path=str(temp_path),
    )

    try:
        result, final_status = await run_in_threadpool(
            manager.ingest_file,
            str(temp_path),
            filename=file.filename,
            mime_type=file.content_type or "application/octet-stream",
            user_id=user_id,
            options=options,
        )
    finally:
        _cleanup_temp(temp_path)

    return IngestionResponse.model_validate(result.to_response(status=final_status))


# ----------------------------------------------------------------------------
# SQL ingest (no file)
# ----------------------------------------------------------------------------
_SQL_WRITE_KEYWORDS = re.compile(
    r"\b(insert|update|delete|merge|drop|alter|create|truncate|replace|grant|revoke|attach|detach|"
    r"pragma|vacuum|copy|call|exec|execute|into|lock|load_extension)\b",
    re.IGNORECASE,
)
_TABLE_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)?$")


def _validate_sql_request(payload: "SQLIngestRequest") -> Optional[str]:
    """Return an error message if the SQL request is unsafe, else ``None``."""
    url = payload.connection_string.strip().lower()
    if url.startswith("sqlite"):
        # A sqlite URL would let the caller read any database file on the server's disk.
        return "SQLite connection strings are not allowed; connect to a database server instead."
    if not payload.query and not payload.table_name:
        return "Provide either `query` or `table_name`."
    if payload.table_name and not _TABLE_NAME.match(payload.table_name.strip()):
        return "`table_name` must be a plain table name (letters, digits, underscore, optional schema prefix)."
    if payload.query:
        # Strip comments and string literals before inspecting the statement.
        q = re.sub(r"--[^\n]*|/\*.*?\*/", " ", payload.query, flags=re.S)
        q_no_strings = re.sub(r"'(?:[^']|'')*'", "''", q).strip().rstrip(";").strip()
        if ";" in q_no_strings:
            return "Only a single SQL statement is allowed."
        if not re.match(r"^(select|with)\b", q_no_strings, re.IGNORECASE):
            return "Only read-only SELECT queries are allowed."
        if _SQL_WRITE_KEYWORDS.search(q_no_strings):
            return "The query contains a keyword that is not allowed in a read-only SELECT."
    return None


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"success": False, "error": {"code": code, "message": message}})


@router_ingestion.post(
    "/sql",
    response_model=IngestionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest a dataset from an external SQL database",
)
async def ingest_sql(
    payload: SQLIngestRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
    manager: IngestionManager = Depends(get_ingestion_manager),
) -> IngestionResponse:
    settings = get_settings()
    if not settings.sql_ingestion_enabled:
        return _error_response(
            403,
            "SQL_INGESTION_DISABLED",
            "External SQL ingestion is disabled. Set SQL_INGESTION_ENABLED=true in backend/.env to allow it.",
        )
    problem = _validate_sql_request(payload)
    if problem:
        return _error_response(400, "SQL_REQUEST_REJECTED", problem)

    result, final_status = await run_in_threadpool(
        manager.ingest_sql,
        connection_string=payload.connection_string,
        query=payload.query,
        table_name=payload.table_name,
        row_limit=payload.row_limit,
        user_id=user_id,
        business_domain=payload.business_domain,
        business_subcategory=payload.business_subcategory,
    )
    return IngestionResponse.model_validate(result.to_response(status=final_status))


# ----------------------------------------------------------------------------
# Read / list / delete
# ----------------------------------------------------------------------------
@router_datasets.get(
    "",
    response_model=List[DatasetSummary],
    summary="List ingested datasets (newest first)",
)
async def list_datasets(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user_id: Optional[str] = Depends(get_optional_user_id),
    manager: IngestionManager = Depends(get_ingestion_manager),
) -> List[DatasetSummary]:
    rows = await run_in_threadpool(
        manager.list_datasets, limit=limit, offset=offset, user_id=user_id
    )
    return [DatasetSummary.model_validate(r) for r in rows]


@router_datasets.get(
    "/{dataset_id}",
    response_model=DatasetSummary,
    summary="Fetch a single dataset by id",
)
async def get_dataset(
    dataset_id: str,
    user_id: Optional[str] = Depends(get_optional_user_id),
    manager: IngestionManager = Depends(get_ingestion_manager),
) -> DatasetSummary:
    row = await run_in_threadpool(
        manager.get_dataset_summary, dataset_id, user_id=user_id
    )
    if not row:
        raise DatasetNotFoundError(f"Dataset '{dataset_id}' not found")
    return DatasetSummary.model_validate(row)


@router_datasets.delete(
    "/{dataset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a dataset (storage object + metadata row)",
)
async def delete_dataset(
    dataset_id: str,
    user_id: Optional[str] = Depends(get_optional_user_id),
    manager: IngestionManager = Depends(get_ingestion_manager),
):
    await run_in_threadpool(manager.delete_dataset, dataset_id, user_id=user_id)
    invalidate_dataset_caches(dataset_id, drop_dataframe=True)
    return None


# ----------------------------------------------------------------------------
# Phase 2 - Profile endpoints
# ----------------------------------------------------------------------------
@router_datasets.get(
    "/{dataset_id}/profile",
    response_model=ProfileResponse,
    summary="Get the Phase 2 profiling result for a dataset",
)
async def get_profile(
    dataset_id: str,
    user_id: Optional[str] = Depends(get_optional_user_id),
    manager: IngestionManager = Depends(get_ingestion_manager),
) -> ProfileResponse:
    row = await run_in_threadpool(
        manager.get_dataset_summary, dataset_id, user_id=user_id
    )
    if row is None:
        raise DatasetNotFoundError(f"Dataset '{dataset_id}' not found")
    return ProfileResponse(
        dataset_id=dataset_id,
        profile=row.get("profile"),
        profiled_at=row.get("profiled_at"),
    )


@router_datasets.post(
    "/{dataset_id}/reprofile",
    response_model=ProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Re-run Phase 2 profiling by re-loading the dataset from storage",
)
async def reprofile(
    dataset_id: str,
    user_id: Optional[str] = Depends(get_optional_user_id),
    manager: IngestionManager = Depends(get_ingestion_manager),
) -> ProfileResponse:
    payload = await run_in_threadpool(
        manager.reprofile_dataset, dataset_id, user_id=user_id
    )
    invalidate_dataset_caches(dataset_id)
    return ProfileResponse(
        dataset_id=dataset_id,
        profile=payload,
        profiled_at=payload.get("metadata", {}).get("generated_at") if payload else None,
    )


# ----------------------------------------------------------------------------
# Business Domain & Column Mapping endpoints
# ----------------------------------------------------------------------------
@router_datasets.get(
    "/{dataset_id}/domain",
    summary="Get selected and auto-detected business domain for a dataset",
)
async def get_dataset_domain(
    dataset_id: str,
    user_id: Optional[str] = Depends(get_optional_user_id),
    manager: IngestionManager = Depends(get_ingestion_manager),
) -> Dict[str, Any]:
    row = await run_in_threadpool(manager.get_dataset_summary, dataset_id, user_id=user_id)
    if row is None:
        raise DatasetNotFoundError(f"Dataset '{dataset_id}' not found")
    meta = row.get("metadata") or {}
    return {
        "dataset_id": dataset_id,
        "business_domain": meta.get("business_domain") or "general_business",
        "business_subcategory": meta.get("business_subcategory"),
        "domain_source": meta.get("domain_source") or "auto_detected",
        "detected_domain": meta.get("detected_domain"),
    }


@router_datasets.put(
    "/{dataset_id}/domain",
    summary="Set or update business domain & subcategory for a dataset",
)
async def update_dataset_domain(
    dataset_id: str,
    payload: DatasetDomainUpdateRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
    manager: IngestionManager = Depends(get_ingestion_manager),
) -> Dict[str, Any]:
    from app.analysis.column_mapper import map_columns_for_domain
    from app.analysis.domain_registry import normalize_domain_id

    norm = normalize_domain_id(payload.business_domain)
    if norm is None:
        raise HTTPException(status_code=400, detail=f"Unsupported business domain: {payload.business_domain}")

    row = await run_in_threadpool(manager.get_dataset_summary, dataset_id, user_id=user_id)
    if row is None:
        raise DatasetNotFoundError(f"Dataset '{dataset_id}' not found")

    profile = row.get("profile") or {}
    mapping = await run_in_threadpool(map_columns_for_domain, norm, profile=profile)
    patch = {
        "business_domain": norm.value,
        "business_subcategory": payload.business_subcategory,
        "domain_source": "user_selected",
        "suggested_column_mapping": mapping.to_dict(),
    }
    await run_in_threadpool(
        manager.supabase.update_dataset_metadata_fields,
        dataset_id,
        patch,
        user_id=user_id,
    )
    invalidate_dataset_caches(dataset_id)
    return {
        "dataset_id": dataset_id,
        "business_domain": norm.value,
        "business_subcategory": payload.business_subcategory,
        "domain_source": "user_selected",
        "mapping": mapping.to_dict(),
    }


@router_datasets.get(
    "/{dataset_id}/mapping",
    summary="Get intelligent domain-aware column mapping for a dataset",
)
async def get_dataset_mapping(
    dataset_id: str,
    business_domain: Optional[str] = Query(default=None),
    user_id: Optional[str] = Depends(get_optional_user_id),
    manager: IngestionManager = Depends(get_ingestion_manager),
) -> Dict[str, Any]:
    from app.analysis.column_mapper import map_columns_for_domain
    from app.analysis.domain_registry import get_domain, normalize_domain_id

    row = await run_in_threadpool(manager.get_dataset_summary, dataset_id, user_id=user_id)
    if row is None:
        raise DatasetNotFoundError(f"Dataset '{dataset_id}' not found")

    meta = row.get("metadata") or {}
    domain = normalize_domain_id(business_domain) or normalize_domain_id(meta.get("business_domain")) or "general_business"
    overrides = meta.get("column_mapping") or {}
    mapping = await run_in_threadpool(map_columns_for_domain, domain, profile=row.get("profile") or {}, overrides=overrides)
    domain_def = get_domain(domain)
    return {
        "dataset_id": dataset_id,
        "business_domain": domain_def.domain_id.value,
        "available_fields": [f.to_dict() for f in domain_def.fields.values()],
        "mapping": mapping.to_dict(),
    }


@router_datasets.put(
    "/{dataset_id}/mapping",
    summary="Confirm or override column mappings for a dataset",
)
async def update_dataset_mapping(
    dataset_id: str,
    payload: DatasetMappingUpdateRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
    manager: IngestionManager = Depends(get_ingestion_manager),
) -> Dict[str, Any]:
    from app.analysis.column_mapper import map_columns_for_domain
    from app.analysis.domain_registry import normalize_domain_id

    row = await run_in_threadpool(manager.get_dataset_summary, dataset_id, user_id=user_id)
    if row is None:
        raise DatasetNotFoundError(f"Dataset '{dataset_id}' not found")

    meta = row.get("metadata") or {}
    domain = normalize_domain_id(payload.business_domain) or normalize_domain_id(meta.get("business_domain")) or "general_business"
    merged_overrides = dict(meta.get("column_mapping") or {})
    merged_overrides.update(payload.overrides)

    mapping = await run_in_threadpool(
        map_columns_for_domain, domain, profile=row.get("profile") or {}, overrides=merged_overrides
    )
    await run_in_threadpool(
        manager.supabase.update_dataset_metadata_fields,
        dataset_id,
        {"column_mapping": merged_overrides, "suggested_column_mapping": mapping.to_dict()},
        user_id=user_id,
    )
    invalidate_dataset_caches(dataset_id)
    return {
        "dataset_id": dataset_id,
        "business_domain": mapping.domain.value,
        "mapping": mapping.to_dict(),
    }


# ============================================================================
# Helpers
# ============================================================================
_CHUNK_SIZE = 1024 * 1024  # 1 MiB


async def _save_upload_to_temp(upload: UploadFile, max_bytes: int) -> Path:
    """Stream `upload` to a temp file, enforcing `max_bytes` along the way."""
    suffix = Path(upload.filename or "").suffix
    fd, temp_name = tempfile.mkstemp(prefix="ingest_", suffix=suffix)
    os.close(fd)
    tmp = Path(temp_name)

    total = 0
    try:
        with open(tmp, "wb") as out:
            while True:
                chunk = await upload.read(_CHUNK_SIZE)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise FileTooLargeError(
                        f"Upload exceeds the maximum size of {max_bytes} bytes",
                        details={"limit_bytes": max_bytes},
                    )
                out.write(chunk)
    except Exception:
        _cleanup_temp(tmp)
        raise
    finally:
        await upload.close()

    return tmp


def _cleanup_temp(path: Path) -> None:
    try:
        if path.exists():
            path.unlink()
    except OSError as exc:  # noqa: BLE001
        log.warning("temp_cleanup_failed", path=str(path), error=str(exc))
