"""Turn text into vectors for search.

Everything else calls get_embedder(); nothing outside this module knows
which provider is used.
"""

import hashlib
import math
import re
from concurrent.futures import ThreadPoolExecutor
from typing import Protocol

from django.conf import settings

from .chunking import estimate_tokens
from .rate_limit import shared_limiter


class EmbeddingError(Exception):
    """Embeddings could not be created."""


class Embedder(Protocol):
    dimensions: int

    def embed_documents(self, items: list[tuple[str, str]]) -> list[list[float]]:
        """Embed (heading, text) pairs, keeping their order."""

    def embed_query(self, text: str) -> list[float]:
        """Embed a search query."""


# gemini-embedding-2 takes the task as a text prefix instead of a task_type.
def document_prompt(heading: str, text: str) -> str:
    return f"title: {heading or 'none'} | text: {text}"


def query_prompt(text: str) -> str:
    return f"task: search result | query: {text}"


class GeminiEmbedder:
    def __init__(
        self,
        *,
        api_key,
        model,
        dimensions,
        batch_size,
        concurrency=1,
        limiter=None,
        client=None,
    ):
        if client is None:
            if not api_key:
                raise EmbeddingError("GEMINI_API_KEY is not set.")
            from google import genai
            from google.genai import types

            client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(
                    timeout=60_000,  # milliseconds
                    # The SDK retries rate limits and server errors with backoff.
                    retry_options=types.HttpRetryOptions(
                        attempts=4, http_status_codes=[408, 429, 500, 502, 503, 504]
                    ),
                ),
            )
        self.client = client
        self.model = model
        self.dimensions = dimensions
        self.batch_size = batch_size
        self.concurrency = max(1, concurrency)
        self.limiter = limiter

    def embed_documents(self, items):
        prompts = [document_prompt(heading, text) for heading, text in items]
        batches = [
            prompts[start : start + self.batch_size]
            for start in range(0, len(prompts), self.batch_size)
        ]
        if self.concurrency == 1 or len(batches) < 2:
            results = [self._embed(batch) for batch in batches]
        else:
            # map() keeps the batch order, and re-raises the first error.
            with ThreadPoolExecutor(max_workers=self.concurrency) as pool:
                results = list(pool.map(self._embed, batches))
        return [vector for batch in results for vector in batch]

    def embed_query(self, text):
        return self._embed([query_prompt(text)])[0]

    def _embed(self, prompts):
        from google.genai import errors, types

        if self.limiter:
            self.limiter.acquire(
                len(prompts), sum(estimate_tokens(prompt) for prompt in prompts)
            )
        # Each text needs its own Content: a plain list of strings would be
        # combined into one embedding.
        contents = [
            types.Content(parts=[types.Part.from_text(text=prompt)])
            for prompt in prompts
        ]
        try:
            response = self.client.models.embed_content(
                model=self.model,
                contents=contents,
                config=types.EmbedContentConfig(output_dimensionality=self.dimensions),
            )
        except errors.APIError as exc:
            summary = (exc.message or "").split("\n")[0]
            raise EmbeddingError(
                f"Gemini embedding request failed ({exc.code} {exc.status}): {summary}"
            ) from exc
        vectors = [embedding.values for embedding in response.embeddings or []]
        if len(vectors) != len(prompts):
            raise EmbeddingError(
                f"Expected {len(prompts)} embeddings, got {len(vectors)}."
            )
        return vectors


class FakeEmbedder:
    """Deterministic vectors for tests and for running without a key.

    Each word is hashed into one position, so texts that share words get
    similar vectors. It has no idea of meaning.
    """

    def __init__(self, dimensions):
        self.dimensions = dimensions

    def embed_documents(self, items):
        return [self._vector(f"{heading} {text}") for heading, text in items]

    def embed_query(self, text):
        return self._vector(text)

    def _vector(self, text):
        vector = [0.0] * self.dimensions
        for word in re.findall(r"\w+", text.lower()):
            digest = hashlib.sha256(word.encode()).digest()
            vector[int.from_bytes(digest[:4], "big") % self.dimensions] += 1.0
        length = math.sqrt(sum(value * value for value in vector))
        if not length:
            vector[0], length = 1.0, 1.0  # empty text still gets a valid vector
        return [value / length for value in vector]


def get_embedder() -> Embedder:
    if settings.EMBEDDINGS_PROVIDER == "fake":
        return FakeEmbedder(settings.EMBEDDING_DIMENSIONS)
    if settings.EMBEDDINGS_PROVIDER == "gemini":
        return GeminiEmbedder(
            api_key=settings.GEMINI_API_KEY,
            model=settings.EMBEDDING_MODEL,
            dimensions=settings.EMBEDDING_DIMENSIONS,
            batch_size=settings.EMBEDDING_BATCH_SIZE,
            concurrency=settings.EMBEDDING_CONCURRENCY,
            limiter=shared_limiter(
                settings.EMBEDDING_MODEL,
                settings.EMBEDDING_REQUESTS_PER_MINUTE,
                settings.EMBEDDING_TOKENS_PER_MINUTE,
            ),
        )
    raise EmbeddingError(f"Unknown EMBEDDINGS_PROVIDER: {settings.EMBEDDINGS_PROVIDER}")
