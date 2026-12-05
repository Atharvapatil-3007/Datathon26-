"""Authentication for the HTTP API (Supabase Auth).

The frontend signs users in with Supabase Auth and sends the access token
(a JWT) as ``Authorization: Bearer <token>``. This module verifies it and
returns the user's id (the token's ``sub``), which every read / write path
already uses to keep datasets isolated between users.

Verification:

* ``SUPABASE_JWT_SECRET`` set and the token is HS256 -> verified locally
  (signature, expiry, audience). Fast, no network.
* Otherwise (e.g. projects on asymmetric signing keys) -> the token is
  checked once against Supabase's ``/auth/v1/user`` endpoint and the answer
  is cached until the token expires (at most 5 minutes).

When auth is not enabled (``AUTH_REQUIRED=false`` or Supabase URL / anon key
missing, e.g. local dev and tests) the API runs single-user: no token is
needed and the legacy ``X-User-Id`` header is honoured.
"""

from __future__ import annotations

import hashlib
import threading
import time
from typing import Dict, Optional, Tuple

import httpx
import jwt
from fastapi import APIRouter, Depends, Header

from app.config.settings import get_settings
from app.ingestion.exceptions import IngestionError
from app.utils.logging import get_logger

log = get_logger(__name__)

_CACHE_TTL_SECONDS = 300
_CACHE_MAX = 2000
_cache: Dict[str, Tuple[str, float]] = {}
_cache_lock = threading.Lock()


class AuthError(IngestionError):
    """401 in the standard error envelope."""

    code = "AUTH_REQUIRED"
    http_status = 401
    expose_message = True  # every AuthError message is written for end users


# ---------------------------------------------------------------------------
# Dependency
# ---------------------------------------------------------------------------
async def get_optional_user_id(
    authorization: Optional[str] = Header(default=None),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
) -> Optional[str]:
    """FastAPI dependency: the signed-in user's id.

    With auth enabled this *requires* a valid Supabase access token and
    raises 401 otherwise. With auth disabled it returns the ``X-User-Id``
    header (or ``None``) so local single-user setups keep working.
    """
    settings = get_settings()
    if not settings.auth_enabled:
        value = (x_user_id or "").strip()
        return value or None

    token = _bearer_token(authorization)
    if not token:
        raise AuthError("Sign in to continue.", code="AUTH_REQUIRED")
    return await verify_token(token)


def _bearer_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    scheme, _, value = authorization.strip().partition(" ")
    if scheme.lower() != "bearer" or not value.strip():
        return None
    return value.strip()


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------
async def verify_token(token: str) -> str:
    """Return the user id for a valid token, else raise ``AuthError``."""
    key = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = time.time()
    with _cache_lock:
        hit = _cache.get(key)
        if hit and hit[1] > now:
            return hit[0]

    settings = get_settings()
    try:
        header = jwt.get_unverified_header(token)
        claims = jwt.decode(token, options={"verify_signature": False})
    except jwt.PyJWTError:
        raise AuthError("Your session is invalid. Please sign in again.", code="INVALID_TOKEN")

    exp = float(claims.get("exp") or 0)
    if exp and exp <= now:
        raise AuthError("Your session has expired. Please sign in again.", code="TOKEN_EXPIRED")

    secret = (settings.supabase_jwt_secret or "").strip()
    if secret and header.get("alg") == "HS256":
        user_id = _verify_locally(token, secret)
    else:
        user_id = await _verify_with_supabase(token)

    expires_at = min(exp or now + _CACHE_TTL_SECONDS, now + _CACHE_TTL_SECONDS)
    with _cache_lock:
        if len(_cache) >= _CACHE_MAX:
            for k in [k for k, (_, t) in _cache.items() if t <= now] or list(_cache)[: _CACHE_MAX // 2]:
                _cache.pop(k, None)
        _cache[key] = (user_id, expires_at)
    return user_id


def _verify_locally(token: str, secret: str) -> str:
    try:
        claims = jwt.decode(token, secret, algorithms=["HS256"], audience="authenticated")
    except jwt.ExpiredSignatureError:
        raise AuthError("Your session has expired. Please sign in again.", code="TOKEN_EXPIRED")
    except jwt.PyJWTError:
        raise AuthError("Your session is invalid. Please sign in again.", code="INVALID_TOKEN")
    user_id = str(claims.get("sub") or "").strip()
    if not user_id:
        raise AuthError("Your session is invalid. Please sign in again.", code="INVALID_TOKEN")
    return user_id


async def _verify_with_supabase(token: str) -> str:
    settings = get_settings()
    url = f"{(settings.supabase_url or '').rstrip('/')}/auth/v1/user"
    headers = {"apikey": settings.supabase_anon_key or "", "Authorization": f"Bearer {token}"}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=5.0)) as client:
            resp = await client.get(url, headers=headers)
    except httpx.HTTPError as exc:
        log.warning("auth_verify_unreachable", error=type(exc).__name__)
        raise AuthError(
            "Couldn't reach Supabase to check your session. Try again in a moment.",
            code="AUTH_UNAVAILABLE",
            http_status=503,
        )
    if resp.status_code in (401, 403):
        raise AuthError("Your session is invalid or expired. Please sign in again.", code="INVALID_TOKEN")
    if resp.status_code != 200:
        log.warning("auth_verify_failed", status=resp.status_code)
        raise AuthError(
            "Supabase couldn't check your session. Try again in a moment.",
            code="AUTH_UNAVAILABLE",
            http_status=503,
        )
    user_id = str((resp.json() or {}).get("id") or "").strip()
    if not user_id:
        raise AuthError("Your session is invalid. Please sign in again.", code="INVALID_TOKEN")
    return user_id


def clear_token_cache_for_tests() -> None:
    with _cache_lock:
        _cache.clear()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
router_auth = APIRouter(prefix="/auth", tags=["auth"])


@router_auth.get("/config", summary="Public Supabase Auth settings for the frontend")
async def auth_config() -> Dict[str, object]:
    """The URL and anon key are public by design (they ship in every
    Supabase web app); the service-role key and JWT secret never leave the
    server."""
    settings = get_settings()
    if not settings.auth_enabled:
        return {"enabled": False, "supabase_url": None, "anon_key": None}
    return {
        "enabled": True,
        "supabase_url": (settings.supabase_url or "").rstrip("/"),
        "anon_key": settings.supabase_anon_key,
    }


@router_auth.get("/me", summary="The signed-in user's id")
async def auth_me(user_id: Optional[str] = Depends(get_optional_user_id)) -> Dict[str, object]:
    return {"user_id": user_id, "auth_enabled": get_settings().auth_enabled}
