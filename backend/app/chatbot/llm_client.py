"""Optional AI explanation layer on top of the chatbot's verified answers.

Design:
  * The chatbot's answer is always constructed from verified evidence by
    ``answer_generator``. The LLM never invents the numbers.
  * With Groq configured (``GROQ_API_KEY`` and ``AI_CHAT_ENABLED``), the AI
    analyst explains that answer in business terms; any number it cannot
    ground in the evidence makes it fall back to the deterministic answer
    (see ``app.ai_analyst.agents.explain_chat_answer``).
  * Without Groq the deterministic answer is returned unchanged.

M7: a second, undocumented path used to call an OpenAI endpoint straight
from ``os.getenv`` (``CHATBOT_LLM_ENABLED`` / ``OPENAI_API_KEY``), bypassing
Settings and sending data to a provider the app doesn't list. It was
removed; Groq is the only provider.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, Optional

from app.chatbot.types import ChatEvidence
from app.utils.logging import get_logger


log = get_logger(__name__)


def is_enabled() -> bool:
    """True if a real LLM should explain the templated answers."""
    return groq_enabled()


def groq_enabled() -> bool:
    from app.config.settings import get_settings

    s = get_settings()
    return s.groq_configured and s.ai_chat_enabled


# Answers that are refusals / missing-data notices are left as-is.
_SKIP_INTENTS = {"unrelated", "unsupported", "greeting", "help"}


def paraphrase(
    deterministic_answer: str,
    evidence: Iterable[ChatEvidence],
    *,
    intent_label: Optional[str] = None,
    analysis_mode: Optional[str] = None,
    business_domain: Optional[str] = None,
    business_subcategory: Optional[str] = None,
    domain_analysis: Optional[Dict[str, Any]] = None,  # kept for callers; unused
    question: Optional[str] = None,
    dataset_id: Optional[str] = None,
) -> str:
    """Optionally rewrite ``deterministic_answer`` into an analyst explanation.

    With Groq configured (``GROQ_API_KEY``), the AI analyst agent explains the
    verified answer in business terms. Any number in its explanation that
    cannot be traced to the evidence makes us fall back to the deterministic
    answer. Without an LLM the deterministic answer is returned unchanged.
    """
    if not is_enabled():
        return deterministic_answer

    evidence = list(evidence)
    if (intent_label or "").lower() in _SKIP_INTENTS:
        return deterministic_answer
    try:
        from app.ai_analyst import agents

        understanding = agents.cached_understanding(dataset_id) or {}
        background = " ".join(
            s for s in (
                understanding.get("business_summary"),
                understanding.get("what_a_row_is"),
                understanding.get("how_to_read_totals"),
            ) if s
        )
        if not background:
            background = f"Business domain: {business_domain or 'general business'}" + (
                f" ({business_subcategory})" if business_subcategory else ""
            )
        explained = agents.explain_chat_answer(
            question=question or intent_label or "",
            deterministic_answer=deterministic_answer,
            evidence_lines=[
                f"{e.label}: {e.display_value or e.value} [{e.status.value.upper()}]" for e in evidence
            ],
            analysis_mode=analysis_mode,
            business_context=background,
        )
        return explained or deterministic_answer
    except Exception as exc:  # noqa: BLE001 — never break the chat on LLM failure
        log.warning("chatbot_groq_explain_failed", error=type(exc).__name__)
        return deterministic_answer
