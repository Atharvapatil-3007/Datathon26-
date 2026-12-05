"""Minimal Groq chat-completions client.

Groq exposes an OpenAI-compatible endpoint, so plain ``httpx`` is enough —
no extra SDK dependency. Features:

* JSON output (``response_format = json_object``) for structured agent replies.
* Retries with back-off on rate limits (429) and transient 5xx errors.
* Model fallback: if the configured model is unavailable (retired, renamed,
  or over capacity) the next model in ``GROQ_FALLBACK_MODELS`` is tried.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import httpx

from app.config.settings import get_settings
from app.utils.logging import get_logger


log = get_logger(__name__)


class AIUnavailableError(Exception):
    """Raised when the AI analyst cannot produce an answer."""

    def __init__(self, message: str, *, code: str = "AI_UNAVAILABLE") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@dataclass
class LLMReply:
    content: str
    model: str
    usage: Dict[str, Any]
    latency_ms: int


_RETRY_STATUSES = {429, 500, 502, 503, 504}
_MODEL_ERRORS = ("model_not_found", "model_decommissioned", "does not exist", "not supported", "decommissioned")


def is_configured() -> bool:
    return get_settings().groq_configured


def chat(
    messages: List[Dict[str, str]],
    *,
    json_mode: bool = True,
    temperature: float = 0.2,
    max_tokens: int = 4096,
    models: Optional[List[str]] = None,
    client: Optional[httpx.Client] = None,
) -> LLMReply:
    """Send ``messages`` to Groq and return the first choice's content.

    Tuned for speed: gpt-oss models run with low reasoning effort, a long
    rate-limit wait moves on to the next model instead of sleeping, and a
    network failure (Groq unreachable) is reported quickly instead of being
    retried on every model.
    """
    settings = get_settings()
    if not settings.groq_configured:
        raise AIUnavailableError(
            "The AI analyst is not configured. Add GROQ_API_KEY to backend/.env and restart the backend.",
            code="AI_NOT_CONFIGURED",
        )

    url = f"{settings.groq_base_url.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {settings.groq_api_key}", "Content-Type": "application/json"}
    owns_client = client is None
    http = client or httpx.Client(
        timeout=httpx.Timeout(settings.groq_timeout_seconds, connect=settings.groq_connect_timeout_seconds),
        proxy=(settings.groq_proxy or "").strip() or None,
    )
    last_error = "unknown error"
    network_failures = 0

    try:
        for model in models or settings.groq_models:
            body: Dict[str, Any] = {
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if json_mode:
                body["response_format"] = {"type": "json_object"}
            if model.startswith("openai/gpt-oss") and settings.groq_reasoning_effort:
                body["reasoning_effort"] = settings.groq_reasoning_effort

            for attempt in range(2):
                started = time.perf_counter()
                try:
                    resp = http.post(url, headers=headers, json=body)
                except httpx.HTTPError as exc:
                    network_failures += 1
                    last_error = f"network error: {exc}"
                    log.warning("groq_network_error", model=model, attempt=attempt, error=str(exc))
                    if network_failures >= 2:
                        # Groq itself is unreachable; other models won't help.
                        raise AIUnavailableError(
                            "Can't reach Groq (api.groq.com). Check the internet connection, VPN or firewall "
                            f"of the machine running the backend. Details: {exc}",
                            code="AI_UNREACHABLE",
                        ) from exc
                    time.sleep(0.5)
                    continue

                latency = int((time.perf_counter() - started) * 1000)
                if resp.status_code == 200:
                    data = resp.json()
                    content = (data.get("choices") or [{}])[0].get("message", {}).get("content") or ""
                    log.info("groq_completion", model=model, latency_ms=latency, usage=data.get("usage"))
                    return LLMReply(content=content, model=data.get("model", model), usage=data.get("usage") or {}, latency_ms=latency)

                err_text = resp.text[:500]
                last_error = f"HTTP {resp.status_code}: {err_text}"
                log.warning("groq_http_error", model=model, status=resp.status_code, attempt=attempt, body=err_text)

                if resp.status_code == 401:
                    raise AIUnavailableError("Groq rejected the API key (401). Check GROQ_API_KEY in backend/.env.", code="AI_AUTH_FAILED")
                if resp.status_code == 400 and "reasoning" in err_text.lower() and "reasoning_effort" in body:
                    body.pop("reasoning_effort", None)  # model doesn't accept it — retry without
                    continue
                if resp.status_code in (400, 404) and any(t in err_text.lower() for t in _MODEL_ERRORS):
                    break  # this model is unusable — try the next one
                if resp.status_code == 413 or "too large" in err_text.lower():
                    break  # prompt exceeds this model's per-request / per-minute limit — try the next one
                if resp.status_code == 400 and json_mode and "json" in err_text.lower():
                    break  # model failed to produce valid JSON — try the next model
                if resp.status_code == 429:
                    retry_after = _retry_after_seconds(resp)
                    if retry_after is not None and retry_after <= 2.0 and attempt == 0:
                        time.sleep(retry_after)
                        continue
                    break  # long wait — a different model (own rate limit) is faster
                if resp.status_code in _RETRY_STATUSES:
                    time.sleep(0.8)
                    continue
                break  # other client errors: move on to the next model
    finally:
        if owns_client:
            http.close()

    raise AIUnavailableError(f"Groq request failed for all configured models ({last_error}).", code="AI_REQUEST_FAILED")


def chat_json(messages: List[Dict[str, str]], **kwargs: Any) -> tuple[Dict[str, Any], LLMReply]:
    """Like :func:`chat` but parses the reply as a JSON object."""
    reply = chat(messages, json_mode=True, **kwargs)
    return parse_json_object(reply.content), reply


def parse_json_object(text: str) -> Dict[str, Any]:
    """Parse a JSON object, tolerating code fences or stray prose around it."""
    cleaned = text.strip()
    fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, re.S)
    if fence:
        cleaned = fence.group(1)
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise AIUnavailableError("The AI analyst returned an unreadable response.", code="AI_BAD_RESPONSE")
        try:
            value = json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError as exc:
            raise AIUnavailableError("The AI analyst returned malformed JSON.", code="AI_BAD_RESPONSE") from exc
    if not isinstance(value, dict):
        raise AIUnavailableError("The AI analyst returned an unexpected response shape.", code="AI_BAD_RESPONSE")
    return value


def _retry_after_seconds(resp: httpx.Response) -> Optional[float]:
    value = resp.headers.get("retry-after")
    if not value:
        return None
    try:
        return min(10.0, float(value))
    except ValueError:
        return None
