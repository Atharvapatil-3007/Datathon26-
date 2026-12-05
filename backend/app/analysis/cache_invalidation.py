"""Drop every in-process cache entry derived from one dataset (M6).

Called whenever a dataset changes or disappears: delete, re-profile, a new
business domain or a new column mapping. Without it the chat kept answering
from a context built on the old mapping for up to 15 minutes, the AI analyst
reused its old "understanding" of the dataset indefinitely, and a deleted
dataset's DataFrame stayed in memory.

Imports are lazy so this module can be used from anywhere without import
cycles (the chatbot and AI analyst both import the analysis package).
"""

from __future__ import annotations

from app.utils.logging import get_logger

log = get_logger(__name__)


def invalidate_dataset_caches(dataset_id: str, *, drop_dataframe: bool = False) -> None:
    """Forget cached chat context and AI understanding for ``dataset_id``.

    ``drop_dataframe`` also evicts the parsed DataFrame; only needed when the
    dataset is deleted (a dataset id always maps to the same file bytes).
    """
    if not dataset_id:
        return
    from app.ai_analyst.agents import forget_understanding
    from app.chatbot.context_builder import invalidate_context_cache

    invalidate_context_cache(dataset_id)
    forget_understanding(dataset_id)
    if drop_dataframe:
        from app.analysis.dataset_loader import evict_dataset

        evict_dataset(dataset_id)
    log.debug("dataset_caches_invalidated", dataset_id=dataset_id, dataframe=drop_dataframe)
