import json
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from retrieval.chunking import Chunk
from retrieval.embedders import FakeEmbedder
from retrieval.evaluation.benchmark import (
    QUERIES,
    CachedEmbedder,
    Result,
    build_haystack,
    chunk_contains,
    heading_line,
    rank_of,
    real_sections,
    summarise,
)
from retrieval.models import GuidelineChunk


class SectionTests(SimpleTestCase):
    def test_reads_every_real_section(self):
        sections = real_sections()
        self.assertEqual(sum(1 for f, _ in sections if f == "bookshop"), 10)
        self.assertEqual(sum(1 for f, _ in sections if f == "vpn"), 13)
        self.assertEqual(
            heading_line(sections[("vpn", 10)]), "10. Account Access and Security"
        )

    def test_every_query_points_at_a_real_section(self):
        sections = real_sections()
        queries = json.loads(QUERIES.read_text())
        self.assertGreaterEqual(len(queries), 20)
        for query in queries:
            self.assertIn((query["file"], query["section"]), sections)
            self.assertIn(query["kind"], {"paraphrase", "exact"})

    def test_needles_are_spread_through_the_filler(self):
        filler = [f"{n}. Filler\nText\n\n" for n in range(1, 31)]
        text = build_haystack(filler, ["A. Needle one", "B. Needle two"])
        self.assertLess(text.index("A. Needle one"), text.index("B. Needle two"))
        self.assertIn("10. Filler", text[: text.index("A. Needle one")])
        self.assertIn("30. Filler", text[text.index("B. Needle two") :])

    def test_chunk_contains_by_packed_heading_or_line(self):
        packed = Chunk(0, "1. A; 2. B", "1. A\nx\n\n2. B\ny", 5)
        single = Chunk(1, "3. C", "body only", 2)
        self.assertTrue(chunk_contains(packed, "2. B"))
        self.assertTrue(chunk_contains(single, "3. C"))
        self.assertFalse(chunk_contains(single, "2. B"))


class ScoringTests(SimpleTestCase):
    def test_rank_and_summary(self):
        self.assertEqual(rank_of([5, 7, 9], {9}), 3)
        self.assertIsNone(rank_of([5, 7], {9}))
        results = [
            Result({}, {"m": 1}),
            Result({}, {"m": 4}),
            Result({}, {"m": None}),
        ]
        summary = summarise(results, "m", ks=(1, 3, 12))
        self.assertEqual(
            (summary["hit@1"], summary["hit@3"], summary["hit@12"]), (1, 1, 2)
        )
        self.assertAlmostEqual(summary["mrr"], (1 + 0.25) / 3)


class CacheTests(SimpleTestCase):
    def test_second_lookup_comes_from_disk(self):
        with tempfile.TemporaryDirectory() as directory:
            first = CachedEmbedder(FakeEmbedder(8), Path(directory))
            vectors = first.embed_documents([("H", "text one"), ("H", "text two")])
            query = first.embed_query("hello")
            self.assertEqual((first.hits, first.misses), (0, 3))

            second = CachedEmbedder(FakeEmbedder(8), Path(directory))
            self.assertEqual(
                second.embed_documents([("H", "text two"), ("H", "text one")]),
                [vectors[1], vectors[0]],
            )
            self.assertEqual(second.embed_query("hello"), query)
            self.assertEqual((second.hits, second.misses), (3, 0))


class ResumeTests(SimpleTestCase):
    def test_a_failed_run_keeps_the_batches_it_finished(self):
        class FailsOnSecondCall(FakeEmbedder):
            calls = 0

            def embed_documents(self, items):
                self.calls += 1
                if self.calls == 2:
                    raise RuntimeError("429")
                return super().embed_documents(items)

        items = [("H", f"text {n}") for n in range(5)]
        with tempfile.TemporaryDirectory() as directory:
            cache = CachedEmbedder(FailsOnSecondCall(8), Path(directory))
            cache.SAVE_EVERY = 2
            with self.assertRaises(RuntimeError):
                cache.embed_documents(items)
            again = CachedEmbedder(FakeEmbedder(8), Path(directory))
            again.embed_documents(items)
            self.assertEqual((again.hits, again.misses), (2, 3))


class CommandTests(TestCase):
    def test_small_run_reports_every_method_and_leaves_no_data(self):
        out = StringIO()
        call_command("evaluate_retrieval", size_mb=0.2, stdout=out)
        report = out.getvalue()
        for method in ["keyword", "vector", "hybrid"]:
            self.assertIn(method, report)
        self.assertIn("paraphrase", report)
        self.assertFalse(GuidelineChunk.objects.exists())
