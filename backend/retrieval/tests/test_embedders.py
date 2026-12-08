import math
import re
import threading
from types import SimpleNamespace
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase, override_settings
from google.genai import errors

from retrieval.embedders import (
    EmbeddingError,
    FakeEmbedder,
    GeminiEmbedder,
    get_embedder,
)


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))  # vectors are normalised


class FakeEmbedderTests(SimpleTestCase):
    def setUp(self):
        self.embedder = FakeEmbedder(768)

    def test_same_text_gives_the_same_normalised_vector(self):
        first = self.embedder.embed_query("Connection failed")
        self.assertEqual(first, self.embedder.embed_query("Connection failed"))
        self.assertEqual(len(first), 768)
        self.assertAlmostEqual(math.sqrt(sum(v * v for v in first)), 1.0)

    def test_shared_words_score_closer(self):
        query = self.embedder.embed_query("VPN connection failed")
        related, unrelated = self.embedder.embed_documents(
            [
                ("Connection Failures", "The VPN connection failed"),
                ("Billing", "Refund the card"),
            ]
        )
        self.assertGreater(cosine(query, related), cosine(query, unrelated))

    def test_empty_text_still_gives_a_valid_vector(self):
        vector = self.embedder.embed_query("")
        self.assertAlmostEqual(math.sqrt(sum(v * v for v in vector)), 1.0)


class RecordingModels:
    """Stands in for client.models; returns one vector per text."""

    def __init__(self, error=None, drop_one=False):
        self.calls = []
        self.error = error
        self.drop_one = drop_one

    def embed_content(self, *, model, contents, config):
        self.calls.append(
            {
                "model": model,
                "texts": [content.parts[0].text for content in contents],
                "dimensions": config.output_dimensionality,
            }
        )
        if self.error:
            raise self.error
        count = len(contents) - (1 if self.drop_one else 0)
        start = sum(len(call["texts"]) for call in self.calls[:-1])
        return SimpleNamespace(
            embeddings=[
                SimpleNamespace(values=[float(start + i)]) for i in range(count)
            ]
        )


def gemini(models, batch_size=100):
    client = SimpleNamespace(models=models)
    return GeminiEmbedder(
        api_key="unused",
        model="gemini-embedding-2",
        dimensions=768,
        batch_size=batch_size,
        client=client,
    )


class GeminiEmbedderTests(SimpleTestCase):
    def test_documents_are_sent_in_batches_and_keep_their_order(self):
        models = RecordingModels()
        items = [(f"Heading {i}", f"text {i}") for i in range(250)]
        vectors = gemini(models).embed_documents(items)
        self.assertEqual([len(call["texts"]) for call in models.calls], [100, 100, 50])
        self.assertEqual(vectors, [[float(i)] for i in range(250)])
        self.assertEqual({call["dimensions"] for call in models.calls}, {768})
        self.assertEqual(models.calls[0]["model"], "gemini-embedding-2")

    def test_documents_and_queries_get_task_prefixes(self):
        models = RecordingModels()
        embedder = gemini(models)
        embedder.embed_documents(
            [("Shipping Issues", "Contact the courier"), ("", "No heading")]
        )
        embedder.embed_query("Where is my order?")
        self.assertEqual(
            models.calls[0]["texts"],
            [
                "title: Shipping Issues | text: Contact the courier",
                "title: none | text: No heading",
            ],
        )
        self.assertEqual(
            models.calls[1]["texts"],
            ["task: search result | query: Where is my order?"],
        )

    def test_api_errors_become_embedding_errors(self):
        error = errors.ClientError(
            429,
            {"error": {"message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}},
        )
        with self.assertRaisesMessage(
            EmbeddingError,
            "Gemini embedding request failed (429 RESOURCE_EXHAUSTED): Quota exceeded",
        ):
            gemini(RecordingModels(error=error)).embed_query("hello")

    def test_missing_embeddings_are_an_error(self):
        with self.assertRaisesMessage(EmbeddingError, "Expected 2 embeddings, got 1"):
            gemini(RecordingModels(drop_one=True)).embed_documents(
                [("a", "b"), ("c", "d")]
            )

    def test_client_retries_rate_limits_and_server_errors(self):
        with mock.patch("google.genai.Client") as client_class:
            GeminiEmbedder(api_key="key", model="m", dimensions=768, batch_size=100)
        options = client_class.call_args.kwargs["http_options"]
        self.assertEqual(options.retry_options.attempts, 4)
        self.assertIn(429, options.retry_options.http_status_codes)
        self.assertIn(503, options.retry_options.http_status_codes)

    def test_missing_key_is_a_clear_error(self):
        with self.assertRaisesMessage(EmbeddingError, "GEMINI_API_KEY is not set"):
            GeminiEmbedder(api_key="", model="m", dimensions=768, batch_size=100)


class ProviderTests(SimpleTestCase):
    def test_tests_always_use_the_fake_providers(self):
        self.assertEqual(settings.EMBEDDINGS_PROVIDER, "fake")
        self.assertEqual(settings.LLM_PROVIDER, "fake")
        self.assertEqual(settings.GEMINI_API_KEY, "")
        self.assertIsInstance(get_embedder(), FakeEmbedder)

    @override_settings(EMBEDDINGS_PROVIDER="gemini", GEMINI_API_KEY="key")
    def test_gemini_provider(self):
        with mock.patch("google.genai.Client"):
            self.assertIsInstance(get_embedder(), GeminiEmbedder)

    @override_settings(EMBEDDINGS_PROVIDER="other")
    def test_unknown_provider(self):
        with self.assertRaisesMessage(EmbeddingError, "Unknown EMBEDDINGS_PROVIDER"):
            get_embedder()


class ParallelBatchTests(SimpleTestCase):
    def test_parallel_batches_keep_the_original_order(self):
        threads = set()

        def embed_content(*, model, contents, config):
            threads.add(threading.get_ident())
            values = [
                float(re.search(r"text (\d+)", c.parts[0].text).group(1))
                for c in contents
            ]
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=[v]) for v in values]
            )

        embedder = GeminiEmbedder(
            api_key="unused",
            model="m",
            dimensions=768,
            batch_size=10,
            concurrency=4,
            client=SimpleNamespace(models=SimpleNamespace(embed_content=embed_content)),
        )
        vectors = embedder.embed_documents([(f"h{i}", f"text {i}") for i in range(95)])
        self.assertEqual(vectors, [[float(i)] for i in range(95)])
        self.assertGreater(len(threads), 1)

    def test_limiter_is_asked_before_each_batch(self):
        limiter = mock.Mock()

        def embed(*, model, contents, config):
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=[0.0]) for _ in contents]
            )

        embedder = GeminiEmbedder(
            api_key="unused",
            model="m",
            dimensions=768,
            batch_size=100,
            limiter=limiter,
            client=SimpleNamespace(models=SimpleNamespace(embed_content=embed)),
        )
        embedder.embed_documents([("h", "x" * 400)] * 150)
        requests = [c.args[0] for c in limiter.acquire.call_args_list]
        self.assertEqual(requests, [100, 50])
