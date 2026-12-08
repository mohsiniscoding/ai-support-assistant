"""Hybrid search over one guideline version's chunks.

Vector search (meaning) and keyword search (exact terms) each return their
best candidates; reciprocal rank fusion combines the two rankings.
"""

import logging
import re

from django.conf import settings
from django.contrib.postgres.search import SearchQuery, SearchRank
from django.db.models import ExpressionWrapper, F, FloatField, Value
from pgvector.django import CosineDistance

from .embedders import EmbeddingError, get_embedder
from .models import GuidelineChunk

logger = logging.getLogger(__name__)

RRF_K = 60  # the usual constant; dampens the gap between rank 1 and rank 2
MAX_QUERY_WORDS = 50
WORD = re.compile(r"[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*")


def keyword_query(text: str):
    """OR the words together, so long messages still match.

    Postgres's natural-language query joins words with AND, which makes a long
    customer message match almost nothing. Ranking still favours chunks that
    match more of the words. Stop words are dropped by Postgres.
    """
    words = list(dict.fromkeys(word.lower() for word in WORD.findall(text)))
    query = None
    for word in words[:MAX_QUERY_WORDS]:
        term = SearchQuery(word, config="english")
        query = term if query is None else query | term
    return query


def keyword_ranking(guideline, text: str, limit: int) -> list[int]:
    query = keyword_query(text)
    if query is None:
        return []
    return list(
        GuidelineChunk.objects.filter(guideline=guideline, search_vector=query)
        .annotate(rank=SearchRank(F("search_vector"), query))
        .order_by("-rank", "position")
        .values_list("id", flat=True)[:limit]
    )


def nearest_chunks(guideline, vector, limit: int):
    """Ids of this guideline's chunks, closest to the vector first, found by
    comparing the vector with every one of them.

    The HNSW index is shared by every company's chunks and approximate:
    filtered to one guideline it can return few rows, or none. Postgres
    chose it from table statistics, so searches failed at random (in tests,
    about one run in four). Ordering by distance + 0 is something the index
    can't serve, so Postgres always reads this guideline's chunks (through
    the guideline_id index) and sorts them exactly. That's fast at this
    size: the 10 MB file's 6,000 chunks take milliseconds.
    """
    distance = ExpressionWrapper(
        CosineDistance("embedding", vector) + Value(0.0), output_field=FloatField()
    )
    return (
        GuidelineChunk.objects.filter(guideline=guideline)
        .order_by(distance)
        .values_list("id", flat=True)[:limit]
    )


def vector_ranking(guideline, text: str, limit: int, query_vector=None) -> list[int]:
    """query_vector lets the retrieval benchmark pass a cached embedding."""
    vector = query_vector or get_embedder().embed_query(text)
    return list(nearest_chunks(guideline, vector, limit))


def fuse(*rankings: list[int]) -> list[int]:
    """Reciprocal rank fusion: score = sum of 1 / (60 + rank) over the lists."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)
    return sorted(scores, key=lambda chunk_id: -scores[chunk_id])


def search_chunks(
    guideline, text: str, limit: int | None = None
) -> list[GuidelineChunk]:
    """Best chunks for the text, most relevant first."""
    limit = limit or settings.RETRIEVAL_TOP_K
    candidates = max(settings.RETRIEVAL_CANDIDATES, limit)
    keywords = keyword_ranking(guideline, text, candidates)
    try:
        vectors = vector_ranking(guideline, text, candidates)
    except EmbeddingError:
        logger.warning(
            "Query embedding failed; using keyword search only.", exc_info=True
        )
        vectors = []
    best = fuse(vectors, keywords)[:limit]
    chunks = GuidelineChunk.objects.in_bulk(best)
    return [chunks[chunk_id] for chunk_id in best]
