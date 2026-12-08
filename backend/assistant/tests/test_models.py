from django.contrib.auth import get_user_model
from django.db.models import RestrictedError
from django.test import TestCase

from assistant.models import Conversation, Exchange
from companies.models import Company, Guideline


class ConversationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("agent")
        # A separate owner, so deleting the agent below only tests created_by.
        self.owner = get_user_model().objects.create_user("owner")
        self.company = Company.objects.create(owner=self.owner, name="Bookshop")
        self.guideline = Guideline.objects.create(
            company=self.company, filename="a.txt", content="text", version=1
        )
        self.conversation = Conversation.objects.create(
            company=self.company, created_by=self.user
        )

    def add_exchange(self, message):
        return Exchange.objects.create(
            conversation=self.conversation,
            guideline=self.guideline,
            customer_message=message,
        )

    def test_new_exchange_is_pending_with_no_steps(self):
        exchange = self.add_exchange("Where is my order?")
        self.assertEqual(exchange.status, Exchange.Status.PENDING)
        self.assertEqual(exchange.steps, [])

    def test_exchanges_come_back_oldest_first(self):
        self.add_exchange("first")
        self.add_exchange("second")
        messages = [e.customer_message for e in self.conversation.exchanges.all()]
        self.assertEqual(messages, ["first", "second"])

    def test_used_guideline_cannot_be_deleted(self):
        self.add_exchange("Where is my order?")
        with self.assertRaises(RestrictedError):
            self.guideline.delete()

    def test_deleting_a_company_deletes_its_history(self):
        self.add_exchange("Where is my order?")
        self.company.delete()
        self.assertFalse(Guideline.objects.exists())
        self.assertFalse(Conversation.objects.exists())
        self.assertFalse(Exchange.objects.exists())

    def test_deleting_an_agent_keeps_the_conversation(self):
        self.user.delete()
        self.conversation.refresh_from_db()
        self.assertIsNone(self.conversation.created_by)
