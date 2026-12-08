from unittest import mock

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import SimpleTestCase, TestCase, override_settings

from companies.services import create_company
from retrieval.context import build_context, search_text, trim_history
from retrieval.embedders import EmbeddingError, FakeEmbedder
from retrieval.search import fuse, keyword_query, search_chunks, vector_ranking

TOPICS = [
    (
        "Shipping Issues",
        "Contact the courier and give the customer a new delivery date.",
    ),
    (
        "Damaged Product Received",
        "Ask for a photo of the damaged book and offer a replacement.",
    ),
    (
        "Payment Problems",
        "Ask the customer to retry the card or use another payment method.",
    ),
    (
        "Connection Failures",
        "Suggest switching server or protocol; error E-5506 means a blocked port.",
    ),
    ("Account Access", "Reset the password and unlock the account."),
]


def guidelines(sections=40, prefix="Topic"):
    """Many distinct sections; the five TOPICS come first."""
    parts = [f"{n}. {title}\n{body}" for n, (title, body) in enumerate(TOPICS, start=1)]
    for n in range(len(TOPICS) + 1, sections + 1):
        parts.append(
            f"{n}. {prefix} {n}\nGeneral advice number {n} about {prefix.lower()} item {n}."
        )
    return "\n\n".join(parts)


# One chunk per section, so tests can tell which section was found.
@override_settings(CHUNK_TARGET_TOKENS=1, RETRIEVAL_TOP_K=3, RETRIEVAL_CANDIDATES=10)
class SearchTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("agent")
        self.guideline = self.company("Bookshop", guidelines()).current_guideline

    def company(self, name, content):
        return create_company(
            name=name, description="", filename="g.txt", content=content, user=self.user
        )

    def headings(self, text, **kwargs):
        return [c.heading for c in search_chunks(self.guideline, text, **kwargs)]

    def test_exact_term_is_found_by_keyword_search(self):
        self.assertEqual(
            self.headings("I keep getting E-5506")[0], "4. Connection Failures"
        )

    def test_meaning_only_match_is_found_by_vector_search(self):
        target = self.guideline.chunks.get(heading="5. Account Access")
        # The query shares no words with the target; only its vector points there.
        with mock.patch.object(
            FakeEmbedder, "embed_query", return_value=list(target.embedding)
        ):
            self.assertEqual(
                self.headings("I'm locked out of my profile")[0], "5. Account Access"
            )

    def test_returns_at_most_the_limit(self):
        self.assertEqual(len(self.headings("courier delivery photo card server")), 3)
        self.assertEqual(len(self.headings("courier", limit=1)), 1)

    def test_query_embedding_failure_falls_back_to_keywords(self):
        with mock.patch.object(
            FakeEmbedder, "embed_query", side_effect=EmbeddingError("down")
        ):
            self.assertEqual(self.headings("courier delivery")[0], "1. Shipping Issues")

    def test_never_returns_another_companys_chunks(self):
        other = self.company("VPN", guidelines(prefix="Router")).current_guideline
        other_ids = set(other.chunks.values_list("id", flat=True))
        found = {
            c.id
            for c in search_chunks(self.guideline, "router courier server", limit=40)
        }
        self.assertFalse(found & other_ids)

    @override_settings(RETRIEVAL_CANDIDATES=50)
    def test_small_company_gets_all_its_chunks_next_to_a_big_one(self):
        # A big company holds most chunks; the small one must still be complete.
        self.company("Big", guidelines(sections=400, prefix="Router"))
        ids = vector_ranking(self.guideline, "courier delivery", 50)
        self.assertEqual(len(ids), 40)  # every chunk of this 40-section guideline
        self.assertEqual(
            set(ids), set(self.guideline.chunks.values_list("id", flat=True))
        )

    @override_settings(RETRIEVAL_CANDIDATES=50)
    def test_vector_search_is_exact_even_if_postgres_prefers_the_shared_index(self):
        # Postgres sometimes chose the shared, approximate HNSW index from
        # its statistics, and then found none of a guideline's chunks. Leave
        # it no plain guideline_id index and no sequential scan, so HNSW
        # looks like the only way; the search must still be exact. The
        # dropped indexes come back when the test's transaction rolls back.
        self.company("Big", guidelines(sections=400, prefix="Router"))
        with connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")  # allows the ALTER
            cursor.execute(
                "ALTER TABLE retrieval_guidelinechunk "
                "DROP CONSTRAINT unique_chunk_position"
            )
            cursor.execute(
                "SELECT indexname FROM pg_indexes "
                "WHERE tablename = 'retrieval_guidelinechunk' "
                "AND indexdef LIKE '%%(guideline_id)%%'"
            )
            for (name,) in cursor.fetchall():
                cursor.execute(f'DROP INDEX "{name}"')
            cursor.execute("SET LOCAL enable_seqscan = off")

        ids = vector_ranking(self.guideline, "where is my parcel", 50)
        self.assertEqual(
            set(ids), set(self.guideline.chunks.values_list("id", flat=True))
        )


class FusionTests(SimpleTestCase):
    def test_chunk_ranked_well_in_both_lists_wins(self):
        vectors = [1, 2, 3]
        keywords = [4, 2, 5]
        self.assertEqual(fuse(vectors, keywords)[0], 2)

    def test_empty_lists(self):
        self.assertEqual(fuse([], []), [])
        self.assertEqual(fuse([7, 8], []), [7, 8])

    def test_keyword_query_ors_the_words(self):
        self.assertIsNone(keyword_query("   "))
        self.assertIn("||", str(keyword_query("parcel late")))


@override_settings(
    CHUNK_TARGET_TOKENS=1, RETRIEVAL_TOP_K=3, FULL_FILE_MAX_TOKENS=50_000
)
class ContextTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user("agent")
        self.guideline = create_company(
            name="Bookshop",
            description="",
            filename="g.txt",
            content=guidelines(),
            user=user,
        ).current_guideline

    def test_small_file_is_sent_whole(self):
        context = build_context(self.guideline, "where is my parcel?")
        self.assertEqual(context.mode, "full")
        self.assertEqual(context.text, self.guideline.content)
        self.assertEqual(context.chunk_positions, [])

    @override_settings(FULL_FILE_MAX_TOKENS=10)
    def test_large_file_sends_the_top_chunks_in_document_order(self):
        context = build_context(
            self.guideline, "card payment retry, courier delivery date"
        )
        self.assertEqual(context.mode, "retrieved")
        self.assertEqual(len(context.chunk_positions), 3)
        self.assertEqual(context.chunk_positions, sorted(context.chunk_positions))
        self.assertIn("### 1. Shipping Issues", context.text)
        self.assertLess(context.token_estimate, self.guideline.token_estimate)

    @override_settings(RETRIEVAL_MODE="always")
    def test_always_mode_searches_even_small_files(self):
        self.assertEqual(build_context(self.guideline, "courier").mode, "retrieved")

    @override_settings(RETRIEVAL_MODE="sometimes")
    def test_unknown_mode_is_an_error(self):
        with self.assertRaisesMessage(ValueError, "RETRIEVAL_MODE"):
            build_context(self.guideline, "courier")

    @override_settings(RETRIEVAL_MODE="always", RETRIEVAL_TOP_K=1)
    def test_follow_up_is_searched_with_the_previous_message(self):
        alone = build_context(self.guideline, "I tried that, still failing")
        with_previous = build_context(
            self.guideline,
            "I tried that, still failing",
            previous_message="Error E-5506 on connect",
        )
        self.assertNotIn("Connection Failures", alone.text)
        self.assertIn("4. Connection Failures", with_previous.text)

    def test_search_text_joins_previous_and_new(self):
        self.assertEqual(
            search_text("still failing", "can't connect"),
            "can't connect\nstill failing",
        )
        self.assertEqual(search_text("hello"), "hello")


class HistoryTests(SimpleTestCase):
    def test_keeps_the_newest_exchanges_that_fit(self):
        exchanges = [("a" * 40, "b" * 40)] * 3 + [
            ("newest", "reply")
        ]  # 20 tokens each, then ~4
        self.assertEqual(trim_history(exchanges, max_tokens=30), exchanges[-2:])
        self.assertEqual(trim_history(exchanges, max_tokens=1000), exchanges)
        self.assertEqual(trim_history(exchanges, max_tokens=1), [])
