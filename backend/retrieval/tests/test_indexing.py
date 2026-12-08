from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.postgres.search import SearchQuery
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from pgvector.django import CosineDistance
from rest_framework.test import APITestCase

from companies.models import Company, Guideline
from companies.services import add_guideline, create_company
from retrieval.embedders import EmbeddingError, FakeEmbedder
from retrieval.models import GuidelineChunk

GUIDELINES = """1. Shipping Issues
Contact the courier and give the customer a new delivery date.

2. Damaged Product Received
Ask for a photo of the damaged book and offer a replacement or refund.

3. Payment Problems
Ask the customer to retry the card or use another payment method.
"""


# One chunk per section, so tests can check which section a search finds.
@override_settings(CHUNK_TARGET_TOKENS=1)
class IndexingTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("agent")

    def upload(self, content=GUIDELINES):
        return create_company(
            name="Bookshop",
            description="",
            filename="g.txt",
            content=content,
            user=self.user,
        )

    def test_upload_stores_chunks_with_embeddings_and_full_text(self):
        company = self.upload()
        guideline = company.current_guideline
        chunks = list(guideline.chunks.all())
        self.assertEqual([c.heading for c in chunks][0], "1. Shipping Issues")
        self.assertEqual(len(chunks), 3)
        self.assertEqual(len(chunks[0].embedding), settings.EMBEDDING_DIMENSIONS)
        self.assertEqual(
            guideline.token_estimate, sum(c.token_estimate for c in chunks)
        )
        self.assertFalse(guideline.chunks.filter(search_vector=None).exists())

    def test_keyword_search_finds_the_right_chunk(self):
        guideline = self.upload().current_guideline
        found = guideline.chunks.filter(
            search_vector=SearchQuery("courier", config="english")
        )
        self.assertEqual([c.heading for c in found], ["1. Shipping Issues"])
        # Stemming: "refunds" matches "refund".
        found = guideline.chunks.filter(
            search_vector=SearchQuery("refunds", config="english")
        )
        self.assertEqual([c.heading for c in found], ["2. Damaged Product Received"])

    def test_vector_search_ranks_the_closest_chunk_first(self):
        guideline = self.upload().current_guideline
        query = FakeEmbedder(settings.EMBEDDING_DIMENSIONS).embed_query(
            "damaged book photo"
        )
        best = guideline.chunks.order_by(CosineDistance("embedding", query)).first()
        self.assertEqual(best.heading, "2. Damaged Product Received")

    def test_each_version_keeps_its_own_chunks(self):
        company = self.upload()
        add_guideline(
            company,
            filename="v2.txt",
            content="1. Refunds\nRefund within 30 days.",
            user=self.user,
        )
        first, second = company.guidelines.order_by("version")
        self.assertEqual(first.chunks.count(), 3)
        self.assertEqual([c.heading for c in second.chunks.all()], ["1. Refunds"])

    def test_embedding_failure_saves_nothing(self):
        with mock.patch.object(
            FakeEmbedder, "embed_documents", side_effect=EmbeddingError("down")
        ):
            with self.assertRaises(EmbeddingError):
                self.upload()
        self.assertFalse(Company.objects.exists())
        self.assertFalse(Guideline.objects.exists())
        self.assertFalse(GuidelineChunk.objects.exists())

    def test_search_indexes_exist(self):
        from django.db import connection

        with connection.cursor() as cursor:
            cursor.execute(
                "select indexdef from pg_indexes where tablename = 'retrieval_guidelinechunk'"
            )
            definitions = " ".join(row[0] for row in cursor.fetchall())
        self.assertIn("USING hnsw (embedding vector_cosine_ops)", definitions)
        self.assertIn("USING gin (search_vector)", definitions)


class UploadApiTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(get_user_model().objects.create_user("agent"))

    def test_indexing_failure_returns_503_and_saves_nothing(self):
        file = SimpleUploadedFile("g.txt", GUIDELINES.encode())
        with mock.patch.object(
            FakeEmbedder, "embed_documents", side_effect=EmbeddingError("down")
        ):
            response = self.client.post(
                "/api/companies/",
                {"name": "Bookshop", "file": file},
                format="multipart",
            )
        self.assertEqual(response.status_code, 503)
        self.assertIn("Couldn't index the guidelines", response.data["detail"])
        self.assertFalse(Company.objects.exists())

    def test_upload_limit_is_10_mb(self):
        self.assertEqual(settings.MAX_GUIDELINE_BYTES, 10 * 1024 * 1024)
