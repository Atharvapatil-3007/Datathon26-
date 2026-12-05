"""Keep internal details out of user-facing error messages.

* ``redact`` scrubs credentials, tokens and local file paths from any text
  that may reach a user (driver / library exceptions often embed them).
* ``error_reference`` makes a short id that is shown to the user and logged
  next to the full exception, so a report can be matched to the server log.
"""

from __future__ import annotations

import re
import uuid

_MAX_LEN = 400

_PATTERNS = [
    # scheme://user:password@host  ->  scheme://***@host
    (re.compile(r"([a-zA-Z][a-zA-Z0-9+.\-]*://)[^\s/@]+@"), r"\1***@"),
    # key=value secrets in DSNs / query strings
    (re.compile(r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|apikey|access_token|refresh_token)\s*[=:]\s*[^\s,;&'\"]+"), r"\1=***"),
    # Bearer tokens
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9\-_.=]+"), "Bearer ***"),
    # JWTs (three base64url segments)
    (re.compile(r"\beyJ[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+"), "***jwt***"),
    # Provider keys: Groq gsk_..., Supabase sb_secret_/sb_publishable_, OpenAI sk-...
    (re.compile(r"\b(gsk_|sb_secret_|sb_publishable_|sk-)[A-Za-z0-9_\-]{8,}"), r"\1***"),
    # Absolute Windows paths (C:\Users\name\...) and POSIX home / tmp paths
    (re.compile(r"[A-Za-z]:\\(?:[^\\\s'\"<>|]+\\)*[^\\\s'\"<>|]*"), "<path>"),
    (re.compile(r"(?<![\w:])/(?:home|Users|tmp|var|etc|opt|root|srv|mnt)/[^\s'\"]*"), "<path>"),
]


def redact(text: object) -> str:
    """Return ``text`` with secrets and local paths removed, length-capped."""
    out = str(text or "")
    for pattern, repl in _PATTERNS:
        out = pattern.sub(repl, out)
    if len(out) > _MAX_LEN:
        out = out[: _MAX_LEN - 1] + "…"
    return out


def error_reference() -> str:
    return uuid.uuid4().hex[:8]
