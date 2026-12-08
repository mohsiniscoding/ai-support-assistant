from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase
from rest_framework.throttling import ScopedRateThrottle

from assistant.llm import FakeProvider, LLMError
from assistant.models import Conversation, Exchange
from companies.models import Company
from companies.services import add_guideline, create_company

CHAT = "/api/chat/"
CONVERSATIONS = "/api/conversations/"
GUIDELINES = "1. Shipping Issues\nContact the courier for a new delivery date."


class FailingProvider:
    model = "broken"

    def suggest(self, system, history, message):
        raise LLMError("The AI took too long to reply.")


class RecordingProvider(FakeProvider):
    def __init__(self):
        self.histories = []

    def suggest(self, system, history, message):
        self.histories.append(list(history))
        return super().suggest(system, history, message)


def use_provider(provider):
    return mock.patch("assistant.services.get_provider", return_value=provider)


class ChatApiTestCase(APITestCase):
    def setUp(self):
        cache.clear()  # chat requests are counted in the cache
        self.user = get_user_model().objects.create_user("agent")
        self.other = get_user_model().objects.create_user("other")
        self.client.force_authenticate(self.user)
        self.company = self.make_company("Bookshop")

    def make_company(self, name, owner=None):
        return create_company(
            name=name,
            description="",
            filename="guidelines.txt",
            content=GUIDELINES,
            user=owner or self.user,
        )

    def chat(self, message="Where is my order?", company=None, **extra):
        data = {"company_id": (company or self.company).pk, "message": message}
        return self.client.post(CHAT, {**data, **extra}, format="json")


class ChatTests(ChatApiTestCase):
    def test_first_message_starts_a_conversation(self):
        response = self.chat()
        self.assertEqual(response.status_code, 201)
        exchange = response.data["exchange"]
        self.assertEqual(exchange["status"], "ok")
        self.assertTrue(exchange["verified"])
        self.assertEqual(exchange["customer_message"], "Where is my order?")
        self.assertEqual(exchange["citations"][0]["section"], "1. Shipping Issues")
        self.assertEqual(exchange["guideline"]["version"], 1)
        self.assertEqual(exchange["context_mode"], "full")
        self.assertEqual(exchange["chunks_used"], exchange["chunks_total"])
        self.assertNotIn("input_tokens", exchange)
        conversation = Conversation.objects.get(pk=response.data["conversation_id"])
        self.assertEqual(conversation.created_by, self.user)
        self.assertEqual(conversation.company, self.company)

    def test_follow_up_continues_the_conversation_with_history(self):
        provider = RecordingProvider()
        with use_provider(provider):
            first = self.chat("Where is my order?")
            conversation_id = first.data["conversation_id"]
            second = self.chat("Still nothing", conversation_id=conversation_id)
        self.assertEqual(second.data["conversation_id"], conversation_id)
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(provider.histories[0], [])
        self.assertEqual(
            provider.histories[1],
            [("Where is my order?", first.data["exchange"]["reply"])],
        )

    def test_uses_the_latest_guidelines_version(self):
        add_guideline(self.company, filename="v2.txt", content="New", user=self.user)
        guideline = self.chat().data["exchange"]["guideline"]
        self.assertEqual((guideline["version"], guideline["filename"]), (2, "v2.txt"))

    def test_ai_failure_is_saved_and_returned(self):
        with use_provider(FailingProvider()):
            response = self.chat()
        self.assertEqual(response.status_code, 201)
        exchange = response.data["exchange"]
        self.assertEqual(exchange["status"], "failed")
        self.assertEqual(exchange["error"], "The AI took too long to reply.")
        self.assertEqual(Exchange.objects.get().status, Exchange.Status.FAILED)

    def test_failed_exchanges_are_left_out_of_history(self):
        with use_provider(FailingProvider()):
            conversation_id = self.chat("Broken").data["conversation_id"]
        provider = RecordingProvider()
        with use_provider(provider):
            self.chat("Second", conversation_id=conversation_id)
        self.assertEqual(provider.histories, [[]])

    def test_company_without_guidelines(self):
        empty = Company.objects.create(owner=self.user, name="Empty")
        response = self.chat(company=empty)
        self.assertEqual(response.status_code, 400)
        self.assertIn("company_id", response.data)

    def test_conversation_from_another_company(self):
        conversation_id = self.chat().data["conversation_id"]
        vpn = self.make_company("VPN")
        response = self.chat(company=vpn, conversation_id=conversation_id)
        self.assertEqual(response.status_code, 400)
        self.assertIn("conversation_id", response.data)

    def test_message_is_required_and_limited(self):
        for message in ["", "   ", "x" * 10_001]:
            with self.subTest(length=len(message)):
                response = self.chat(message)
                self.assertEqual(response.status_code, 400)
                self.assertIn("message", response.data)
        self.assertEqual(self.chat("x" * 10_000).status_code, 201)

    def test_unknown_company(self):
        self.assertEqual(self.chat(company=Company(pk=999_999)).status_code, 404)

    def test_rate_limited(self):
        with mock.patch.dict(ScopedRateThrottle.THROTTLE_RATES, {"chat": "2/min"}):
            self.assertEqual(self.chat().status_code, 201)
            self.assertEqual(self.chat().status_code, 201)
            self.assertEqual(self.chat().status_code, 429)


class RetryTests(ChatApiTestCase):
    def retry(self, exchange_id):
        return self.client.post(f"/api/exchanges/{exchange_id}/retry/")

    def test_retry_fixes_a_failed_exchange(self):
        with use_provider(FailingProvider()):
            exchange_id = self.chat().data["exchange"]["id"]
        response = self.retry(exchange_id)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["exchange"]["id"], exchange_id)
        self.assertEqual(response.data["exchange"]["status"], "ok")
        self.assertEqual(response.data["exchange"]["error"], "")
        self.assertEqual(Exchange.objects.count(), 1)

    def test_retry_keeps_the_original_guidelines_version(self):
        with use_provider(FailingProvider()):
            exchange_id = self.chat().data["exchange"]["id"]
        add_guideline(self.company, filename="v2.txt", content="New", user=self.user)
        guideline = self.retry(exchange_id).data["exchange"]["guideline"]
        self.assertEqual(guideline["version"], 1)

    def test_only_failed_exchanges_can_be_retried(self):
        exchange_id = self.chat().data["exchange"]["id"]
        response = self.retry(exchange_id)
        self.assertEqual(response.status_code, 409)


class HistoryTests(ChatApiTestCase):
    def test_lists_own_conversations_newest_activity_first(self):
        first = self.chat("First chat").data["conversation_id"]
        second = self.chat("Second chat").data["conversation_id"]
        self.chat("Follow-up", conversation_id=first)
        response = self.client.get(CONVERSATIONS)
        self.assertEqual(response.data["count"], 2)
        rows = response.data["results"]
        self.assertEqual([row["id"] for row in rows], [first, second])
        self.assertEqual(rows[0]["preview"], "First chat")
        self.assertEqual(rows[0]["exchange_count"], 2)
        self.assertEqual(
            rows[0]["company"], {"id": self.company.pk, "name": "Bookshop"}
        )

    def test_preview_is_shortened(self):
        self.chat("x" * 500)
        row = self.client.get(CONVERSATIONS).data["results"][0]
        self.assertEqual(len(row["preview"]), 200)

    def test_filter_by_company(self):
        vpn = self.make_company("VPN")
        self.chat()
        vpn_chat = self.chat(company=vpn).data["conversation_id"]
        rows = self.client.get(CONVERSATIONS, {"company": vpn.pk}).data["results"]
        self.assertEqual([row["id"] for row in rows], [vpn_chat])
        bad = self.client.get(CONVERSATIONS, {"company": "abc"})
        self.assertEqual(bad.status_code, 400)

    def test_pagination(self):
        for _ in range(21):
            Conversation.objects.create(company=self.company, created_by=self.user)
        first_page = self.client.get(CONVERSATIONS).data
        self.assertEqual((first_page["count"], len(first_page["results"])), (21, 20))
        second_page = self.client.get(CONVERSATIONS, {"page": 2}).data
        self.assertEqual(len(second_page["results"]), 1)

    def test_page_size_can_be_chosen_up_to_100(self):
        Conversation.objects.bulk_create(
            Conversation(company=self.company, created_by=self.user) for _ in range(120)
        )
        ten = self.client.get(CONVERSATIONS, {"page_size": 10}).data
        self.assertEqual(len(ten["results"]), 10)
        capped = self.client.get(CONVERSATIONS, {"page_size": 500}).data
        self.assertEqual(len(capped["results"]), 100)

    @override_settings(RETRIEVAL_MODE="always")
    def test_searched_reply_lists_the_sections_it_was_given(self):
        exchange = self.chat().data["exchange"]
        self.assertEqual(exchange["context_mode"], "retrieved")
        self.assertEqual(len(exchange["searched"]), exchange["chunks_used"])
        self.assertEqual(exchange["searched"][0]["heading"], "1. Shipping Issues")
        self.assertIn("Contact the courier", exchange["searched"][0]["text"])

    def test_whole_file_reply_lists_no_searched_sections(self):
        exchange = self.chat().data["exchange"]
        self.assertEqual(exchange["context_mode"], "full")
        self.assertEqual(exchange["searched"], [])

    @override_settings(RETRIEVAL_MODE="always")
    def test_detail_loads_searched_sections_in_one_query(self):
        conversation_id = self.chat("First").data["conversation_id"]
        for message in ["Second", "Third"]:
            self.chat(message, conversation_id=conversation_id)
        url = f"{CONVERSATIONS}{conversation_id}/"
        with self.assertNumQueries(3):  # conversation, exchanges, their chunks
            exchanges = self.client.get(url).data["exchanges"]
        self.assertTrue(all(e["searched"] for e in exchanges))

    def test_list_queries_do_not_grow_with_rows(self):
        for _ in range(5):
            self.chat()
        with self.assertNumQueries(2):  # count + one page
            self.client.get(CONVERSATIONS)

    def test_detail_shows_every_exchange_in_order(self):
        with use_provider(FailingProvider()):
            conversation_id = self.chat("Broken").data["conversation_id"]
        self.chat("Works", conversation_id=conversation_id)
        url = f"{CONVERSATIONS}{conversation_id}/"
        with self.assertNumQueries(2):  # conversation + its exchanges
            response = self.client.get(url)
        exchanges = response.data["exchanges"]
        self.assertEqual(
            [e["customer_message"] for e in exchanges], ["Broken", "Works"]
        )
        self.assertEqual([e["status"] for e in exchanges], ["failed", "ok"])
        self.assertNotIn("content", exchanges[0]["guideline"])


class OtherAgentTests(ChatApiTestCase):
    """Another agent's companies, conversations and exchanges are not found."""

    def setUp(self):
        super().setUp()
        theirs = self.make_company("Their shop", owner=self.other)
        self.client.force_authenticate(self.other)
        response = self.chat(company=theirs)
        self.conversation_id = response.data["conversation_id"]
        self.exchange_id = response.data["exchange"]["id"]
        self.their_company = theirs
        self.client.force_authenticate(self.user)

    def test_cannot_chat_with_their_company(self):
        self.assertEqual(self.chat(company=self.their_company).status_code, 404)

    def test_cannot_continue_their_conversation(self):
        response = self.chat(conversation_id=self.conversation_id)
        self.assertEqual(response.status_code, 404)

    def test_cannot_see_their_conversations(self):
        self.assertEqual(self.client.get(CONVERSATIONS).data["count"], 0)
        detail = self.client.get(f"{CONVERSATIONS}{self.conversation_id}/")
        self.assertEqual(detail.status_code, 404)

    def test_cannot_retry_their_exchange(self):
        Exchange.objects.filter(pk=self.exchange_id).update(status="failed")
        response = self.client.post(f"/api/exchanges/{self.exchange_id}/retry/")
        self.assertEqual(response.status_code, 404)
