"""Per-caller rate limiting (in-memory sliding window).

Three budgets per caller, per minute:

* ``ai``      — routes that call the Groq LLM (``/ai/explain``, ``/chat/query``).
  Protects the Groq quota and bill.
* ``heavy``   — CPU / IO heavy work: uploads, SQL ingest, analysis runs,
  re-profiling.
* ``default`` — every other ``/api/`` route.

The caller is the signed-in user (hash of the bearer token), else the
``X-User-Id`` header (auth disabled), else the client IP. Health / docs are
never limited.

In-memory means per process: with several workers each one keeps its own
counters. That is fine for a single-instance deployment; use Redis-backed
limiting if this ever runs on several instances.
"""

from __future__ import annotations

import hashlib
import math
import re
import threading
import time
from collections import deque
from typing import Deque, Dict, Optional, Tuple

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.config.settings import get_settings
from app.utils.logging import get_logger

log = get_logger(__name__)

_WINDOW_SECONDS = 60.0

_AI_ROUTES = re.compile(r"^/api/v1/(ai/explain|chat/query)$")
_HEAVY_ROUTES = re.compile(
    r"^/api/v1/(ingestion/(upload|sql)|analysis/(self|merger|benchmark|domain|scenario|investment|solutions|domains/detect)"
    r"|datasets/[^/]+/reprofile)$"
)


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._hits: Dict[Tuple[str, str], Deque[float]] = {}
        self._lock = threading.Lock()
        self._last_sweep = time.monotonic()

    def hit(self, bucket: str, key: str, limit: int, now: Optional[float] = None) -> Optional[float]:
        """Record a request. Returns ``None`` if allowed, else seconds to wait."""
        now = time.monotonic() if now is None else now
        cutoff = now - _WINDOW_SECONDS
        with self._lock:
            if now - self._last_sweep > _WINDOW_SECONDS * 5:
                self._sweep(cutoff)
                self._last_sweep = now
            q = self._hits.setdefault((bucket, key), deque())
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                return max(q[0] + _WINDOW_SECONDS - now, 0.0)
            q.append(now)
            return None

    def _sweep(self, cutoff: float) -> None:
        for k in [k for k, q in self._hits.items() if not q or q[-1] <= cutoff]:
            del self._hits[k]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


_limiter = SlidingWindowLimiter()


def reset_rate_limits_for_tests() -> None:
    _limiter.reset()


def classify(method: str, path: str) -> Optional[str]:
    if not path.startswith("/api/") or method == "OPTIONS":
        return None
    if method == "POST" and _AI_ROUTES.match(path):
        return "ai"
    if method == "POST" and _HEAVY_ROUTES.match(path):
        return "heavy"
    return "default"


def caller_key(request: Request) -> str:
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer ") and len(auth) > 7:
        return "t:" + hashlib.sha256(auth[7:].strip().encode("utf-8")).hexdigest()[:32]
    user = (request.headers.get("x-user-id") or "").strip()
    if user:
        return "u:" + user[:128]
    return "ip:" + (request.client.host if request.client else "unknown")


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        settings = get_settings()
        if not settings.rate_limit_enabled:
            return await call_next(request)
        bucket = classify(request.method, request.url.path)
        if bucket is None:
            return await call_next(request)

        limit = {
            "ai": settings.rate_limit_ai_per_minute,
            "heavy": settings.rate_limit_heavy_per_minute,
            "default": settings.rate_limit_default_per_minute,
        }[bucket]
        if limit <= 0:
            return await call_next(request)

        wait = _limiter.hit(bucket, caller_key(request), limit)
        if wait is None:
            return await call_next(request)

        retry_after = max(1, math.ceil(wait))
        log.info("rate_limited", bucket=bucket, path=request.url.path, retry_after=retry_after)
        what = {
            "ai": "AI requests",
            "heavy": "uploads and analysis runs",
            "default": "requests",
        }[bucket]
        return JSONResponse(
            status_code=429,
            headers={"Retry-After": str(retry_after)},
            content={
                "success": False,
                "error": {
                    "code": "RATE_LIMITED",
                    "message": f"Too many {what} — limit is {limit} per minute. Try again in {retry_after} s.",
                    "details": {"bucket": bucket, "limit_per_minute": limit, "retry_after_seconds": retry_after},
                },
            },
        )
