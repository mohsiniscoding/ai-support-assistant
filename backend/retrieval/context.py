"""Decide what the AI sees: the whole guidelines file, or the best chunks."""

from dataclasses import dataclass, field

from django.conf import settings

from .chunking import estimate_tokens
from .search import search_chunks


@dataclass
class Context:
    mode: str  # "full" or "retrieved"
    text: str
    chunk_positions: list[int] = field(default_factory=list)
    token_estimate: int = 0


def search_text(message: str, previous_message: str = "") -> str:
    """A follow-up like "still failing" needs the previous message to be searchable."""
    return f"{previous_message}\n{message}".strip()


def build_context(
    guideline,
    message: str,
    previous_message: str = "",
    *,
    force_retrieval: bool = False,
    top_k: int | None = None,
) -> Context:
    """force_retrieval and top_k let a caller shrink the context after a
    "prompt too long" error."""
    mode = "always" if force_retrieval else settings.RETRIEVAL_MODE
    if mode not in ("auto", "always"):
        raise ValueError(f"RETRIEVAL_MODE must be 'auto' or 'always', not {mode!r}")

    if mode == "auto" and guideline.token_estimate <= settings.FULL_FILE_MAX_TOKENS:
        return Context("full", guideline.content, [], guideline.token_estimate)

    chunks = search_chunks(guideline, search_text(message, previous_message), top_k)
    chunks.sort(key=lambda chunk: chunk.position)  # read in document order
    text = "\n\n".join(f"### {chunk.heading}\n{chunk.text}" for chunk in chunks)
    return Context(
        "retrieved",
        text,
        [chunk.position for chunk in chunks],
        estimate_tokens(text),
    )


def trim_history(exchanges: list[tuple[str, str]], max_tokens: int | None = None):
    """Keep the newest (message, reply) pairs that fit the budget, oldest first."""
    budget = settings.HISTORY_MAX_TOKENS if max_tokens is None else max_tokens
    kept, used = [], 0
    for message, reply in reversed(exchanges):
        size = estimate_tokens(message) + estimate_tokens(reply)
        if used + size > budget:
            break
        kept.append((message, reply))
        used += size
    return list(reversed(kept))
