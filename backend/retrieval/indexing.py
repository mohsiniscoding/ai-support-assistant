"""Turn guideline text into stored, searchable chunks.

index_text() is slow (it calls the embedding API), so callers run it before
opening a database transaction. Moving indexing to a background job later
means calling these two functions from the job instead.
"""

import logging
import time

from django.conf import settings
from django.contrib.postgres.search import SearchVector

from .chunking import split_into_chunks
from .embedders import get_embedder
from .models import GuidelineChunk

logger = logging.getLogger(__name__)


def index_text(text: str) -> list[GuidelineChunk]:
    """Split text into chunks and embed them. Returns unsaved chunks."""
    chunks = split_into_chunks(
        text,
        target_tokens=settings.CHUNK_TARGET_TOKENS,
        max_tokens=settings.CHUNK_MAX_TOKENS,
        overlap_tokens=settings.CHUNK_OVERLAP_TOKENS,
    )
    started = time.monotonic()
    vectors = get_embedder().embed_documents([(c.heading, c.text) for c in chunks])
    logger.info(
        "Indexed %s chunks (%s tokens) in %.1fs",
        len(chunks),
        sum(c.token_estimate for c in chunks),
        time.monotonic() - started,
    )
    return [
        GuidelineChunk(
            position=chunk.position,
            heading=chunk.heading,
            text=chunk.text,
            token_estimate=chunk.token_estimate,
            embedding=vector,
        )
        for chunk, vector in zip(chunks, vectors, strict=True)
    ]


def save_chunks(guideline, chunks: list[GuidelineChunk]) -> None:
    """Store chunks for a guideline version and fill their full-text field."""
    for chunk in chunks:
        chunk.guideline = guideline
    GuidelineChunk.objects.bulk_create(chunks, batch_size=500)
    # Headings weigh more than body text in keyword search.
    GuidelineChunk.objects.filter(guideline=guideline).update(
        search_vector=SearchVector("heading", weight="A", config="english")
        + SearchVector("text", weight="B", config="english")
    )
