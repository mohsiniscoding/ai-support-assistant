from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from assistant.models import Conversation, Exchange
from companies.models import Company
from retrieval.models import GuidelineChunk

User = get_user_model()


def no_ai(*args, **kwargs):
    raise AssertionError("seed_demo must not call an AI provider")


@override_settings(DEBUG=True)
@mock.patch("assistant.services.get_provider", no_ai)
@mock.patch("retrieval.indexing.get_embedder", no_ai)
class SeedDemoTests(TestCase):
    def seed(self):
        call_command("seed_demo", stdout=StringIO())

    def test_creates_agents_companies_and_chats_without_ai_calls(self):
        self.seed()
        emma = User.objects.get(username="emma")
        self.assertEqual(emma.get_full_name(), "Emma Clarke")
        self.assertTrue(emma.check_password("password!1"))
        self.assertEqual(
            set(Company.objects.filter(owner=emma).values_list("name", flat=True)),
            {"Inkwell Books", "Cascade VPN"},
        )
        self.assertEqual(Company.objects.filter(owner__username="james").count(), 1)
        self.assertEqual(Conversation.objects.count(), 6)
        self.assertEqual(Exchange.objects.count(), 7)
        self.assertFalse(Exchange.objects.exclude(status="ok").exists())
        self.assertTrue(GuidelineChunk.objects.exists())

    def test_rerunning_replaces_demo_data_and_keeps_other_users(self):
        other = User.objects.create_user("agent1")
        Company.objects.create(owner=other, name="Mine")
        self.seed()
        self.seed()
        self.assertEqual(User.objects.filter(username__in=["emma", "james"]).count(), 2)
        self.assertEqual(Conversation.objects.count(), 6)
        self.assertTrue(Company.objects.filter(owner=other, name="Mine").exists())

    def test_plain_seed_leaves_out_the_demo_account(self):
        self.seed()
        self.assertFalse(User.objects.filter(username="demo").exists())

    # Smaller counts keep the test quick; the shape is the same.
    @mock.patch("assistant.seed.demo.BULK_CHATS_PER_COMPANY", 3)
    @mock.patch("assistant.seed.demo.BULK_EXCHANGES_PER_CHAT", 5)
    def test_demo_account_flag_adds_a_large_agent(self):
        call_command("seed_demo", "--demo-account", stdout=StringIO())
        call_command("seed_demo", "--demo-account", stdout=StringIO())  # reruns

        demo = User.objects.get(username="demo")
        self.assertTrue(demo.check_password("password!1"))
        self.assertEqual(Company.objects.filter(owner=demo).count(), 20)
        chats = Conversation.objects.filter(created_by=demo)
        self.assertEqual(chats.count(), 60)
        self.assertEqual(Exchange.objects.filter(conversation__in=chats).count(), 300)
        self.assertEqual(User.objects.filter(username="emma").count(), 1)

        # Spread over time, with replies after their chat started.
        oldest, newest = chats.order_by("created_at")[0], chats.latest("created_at")
        self.assertGreater(newest.created_at - oldest.created_at, timedelta(days=50))
        first = oldest.exchanges.first()
        self.assertGreaterEqual(first.created_at, oldest.created_at)
        self.assertEqual(first.guideline.company, oldest.company)

    def test_stops_when_the_embedding_model_differs(self):
        with override_settings(EMBEDDING_MODEL="another-model"):
            with self.assertRaisesMessage(CommandError, "seed_demo --record"):
                self.seed()


@override_settings(DEBUG=False)
class SeedDemoSafetyTests(TestCase):
    def test_refuses_outside_local_development(self):
        with self.assertRaisesMessage(CommandError, "DEBUG=True"):
            call_command("seed_demo", stdout=StringIO())
        self.assertFalse(User.objects.filter(username="emma").exists())
