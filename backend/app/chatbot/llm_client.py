"""Pluggable LLM client (optional paraphrase layer).

Design:
  * The chatbot's answer is always constructed from verified evidence by
    ``answer_generator``. The LLM never touches the numbers.
  * When ``CHATBOT_LLM_ENABLED=true`` is set in the environment, this module
    can be extended to call an OpenAI-compatible endpoint that rewrites the
    answer into a smoother tone while preserving every numeric token.
  * Out of the box, no network dependency exists and the paraphrase is a
    no-op — we return the deterministic answer as-is.

If a future integrator plugs in a real LLM, the ``paraphrase()`` function
below is the only place that should change. It also verifies that no numeric
value present in the evidence disappears after paraphrase — if that check
fails, the deterministic answer is returned instead.
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, Iterable, List, Optional

from app.chatbot.prompts import build_domain_mode_prompt
from app.chatbot.types import ChatEvidence
from app.utils.logging import get_logger


log = get_logger(__name__)


_NUMBER_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


def is_enabled() -> bool:
    """True if a real LLM should be called on top of templated answers."""
    return os.getenv("CHATBOT_LLM_ENABLED", "").strip().lower() in ("1", "true", "yes")


def paraphrase(
    deterministic_answer: str,
    evidence: Iterable[ChatEvidence],
    *,
    intent_label: Optional[str] = None,
    analysis_mode: Optional[str] = None,
    business_domain: Optional[str] = None,
    business_subcategory: Optional[str] = None,
    domain_analysis: Optional[Dict[str, Any]] = None,
) -> str:
    """Optionally rewrite ``deterministic_answer`` while preserving numbers.

    In the default configuration (no LLM), returns the deterministic answer
    unchanged. If a provider is wired up later:

      1. Send the deterministic answer + evidence to the model with a strict
         system prompt that injects industry + mode context and forbids changing
         numeric values.
      2. Verify every number from the source appears in the rewrite.
      3. If verification fails, fall back to the deterministic answer.
    """
    if not is_enabled():
        return deterministic_answer

    system_prompt = build_domain_mode_prompt(
        analysis_mode=analysis_mode,
        business_domain=business_domain,
        business_subcategory=business_subcategory,
        domain_analysis=domain_analysis,
    )

    try:
        rewritten: Optional[str] = None
        openai_key = os.getenv("OPENAI_API_KEY", "").strip()
        if openai_key:
            import httpx

            model = os.getenv("CHATBOT_LLM_MODEL", "gpt-4o-mini")
            base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
            evidence_lines = "\n".join(
                f"- {e.label}: {e.display_value or e.value} [{e.status.value.upper()}]"
                for e in evidence
            )
            resp = httpx.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {openai_key}"},
                json={
                    "model": model,
                    "temperature": 0.1,
                    "messages": [
                        {
                            "role": "system",
                            "content": system_prompt,
                        },
                        {
                            "role": "user",
                            "content": (
                                f"Intent: {intent_label}\n"
                                f"Mode: {analysis_mode or 'self_analysis'}\n"
                                f"Domain: {business_domain or 'general_business'}\n\n"
                                f"Verified Analysis:\n{deterministic_answer}\n\n"
                                f"Evidence:\n{evidence_lines}"
                            ),
                        },
                    ],
                },
                timeout=15.0,
            )
            if resp.status_code == 200:
                data = resp.json()
                rewritten = (
                    data.get("choices", [{}])[0]
                    .get("message", {})
                    .get("content")
                )
    except Exception as exc:  # noqa: BLE001
        log.warning("chatbot_llm_paraphrase_failed", error=str(exc))
        rewritten = None

    if not rewritten:
        return deterministic_answer

    if not _preserves_numbers(deterministic_answer, rewritten):
        log.warning("chatbot_llm_paraphrase_number_mismatch")
        return deterministic_answer

    return rewritten


def _preserves_numbers(source: str, rewrite: str) -> bool:
    source_numbers = set(_NUMBER_RE.findall(source))
    rewrite_numbers = set(_NUMBER_RE.findall(rewrite))
    return source_numbers.issubset(rewrite_numbers)
