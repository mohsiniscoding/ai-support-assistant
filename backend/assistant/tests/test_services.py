from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from assistant.llm import (
    Citation,
    FakeProvider,
    LLMError,
    LLMResult,
    PromptTooLong,
    Suggestion,
)
from assistant.models import Conversation, Exchange
from assistant.services import answer, history_for
from companies.services import create_company

GUIDELINES = "1. Shipping Issues\nContact the courier for a new delivery date.\n\n2. Refunds\nRefund within 30 days."


def result(quote="Contact the courier for a new delivery date.", tokens=(100, 20, 10)):
    return LLMResult(
        suggestion=Suggestion(
            reply="Hello [Name], we will contact the courier.",
            steps=["Contact the courier"],
            citations=[Citation(section="1. Shipping Issues", quote=quote)],
            needs_escalation=False,
        ),
        model="gemini-test",
        input_tokens=tokens[0],
        output_tokens=tokens[1],
        cached_tokens=tokens[2],
        latency_ms=50,
    )


class AnswerTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user("agent")
        self.company = create_company(
            name="Bookshop",
            description="",
            filename="g.txt",
            content=GUIDELINES,
            user=user,
        )
        self.conversation = Conversation.objects.create(
            company=self.company, created_by=user
        )

    def exchange(self, message="Where is my parcel?", **fields):
        return Exchange.objects.create(
            conversation=self.conversation,
            guideline=self.company.current_guideline,
            customer_message=message,
            **fields,
        )

    def run_with(self, *outcomes):
        provider = mock.Mock(spec=FakeProvider)
        provider.suggest.side_effect = list(outcomes)
        with mock.patch("assistant.services.get_provider", return_value=provider):
            return answer(self.exchange()), provider

    def test_saves_a_verified_suggestion(self):
        exchange, _ = self.run_with(result())
        exchange.refresh_from_db()
        self.assertEqual(exchange.status, Exchange.Status.OK)
        self.assertTrue(exchange.verified)
        self.assertEqual(exchange.citations[0]["section"], "1. Shipping Issues")
        self.assertEqual(exchange.steps, ["Contact the courier"])
        self.assertEqual(exchange.context_mode, "full")
        self.assertEqual(
            (
                exchange.model,
                exchange.input_tokens,
                exchange.output_tokens,
                exchange.cached_tokens,
            ),
            ("gemini-test", 100, 20, 10),
        )

    def test_bad_quote_gets_one_corrective_retry(self):
        exchange, provider = self.run_with(result(quote="made-up policy"), result())
        self.assertTrue(exchange.verified)
        self.assertEqual(provider.suggest.call_count, 2)
        self.assertIn("made-up policy", provider.suggest.call_args_list[1].args[0])
        self.assertEqual(exchange.input_tokens, 200)  # both attempts counted

    def test_claimed_action_gets_a_corrective_retry(self):
        claimed = result()
        claimed.suggestion.reply = "Hello [Name], I have checked with the courier."
        exchange, provider = self.run_with(claimed, result())
        self.assertTrue(exchange.verified)
        self.assertIn("already done", provider.suggest.call_args_list[1].args[0])
        self.assertNotIn("I have checked", exchange.reply)

    def test_still_wrong_after_retry_is_saved_unverified(self):
        exchange, _ = self.run_with(
            result(quote="made-up"), result(quote="also made-up")
        )
        self.assertEqual(exchange.status, Exchange.Status.OK)
        self.assertFalse(exchange.verified)
        self.assertTrue(exchange.reply)

    def test_ai_failure_is_saved_with_the_reason(self):
        exchange, _ = self.run_with(
            LLMError("The AI request failed (503 UNAVAILABLE).")
        )
        self.assertEqual(exchange.status, Exchange.Status.FAILED)
        self.assertIn("503", exchange.error)
        self.assertEqual(exchange.reply, "")

    def test_prompt_too_long_retries_with_smaller_context(self):
        exchange, provider = self.run_with(PromptTooLong("too long"), result())
        self.assertEqual(exchange.status, Exchange.Status.OK)
        self.assertEqual(exchange.context_mode, "retrieved")
        self.assertEqual(provider.suggest.call_count, 2)

    @override_settings(LLM_PROVIDER="fake")
    def test_runs_end_to_end_with_the_fake_provider(self):
        exchange = answer(self.exchange())
        self.assertEqual(exchange.status, Exchange.Status.OK)
        self.assertTrue(exchange.verified)
        self.assertEqual(exchange.model, "fake")

    def test_history_includes_only_earlier_successful_exchanges(self):
        self.exchange("first", status=Exchange.Status.OK, reply="r1")
        self.exchange("broken", status=Exchange.Status.FAILED)
        self.exchange("second", status=Exchange.Status.OK, reply="r2")
        current = self.exchange("current")
        self.exchange("later", status=Exchange.Status.OK, reply="r3")
        self.assertEqual(history_for(current), [("first", "r1"), ("second", "r2")])

    @override_settings(MAX_HISTORY_EXCHANGES=1)
    def test_history_limit(self):
        self.exchange("first", status=Exchange.Status.OK, reply="r1")
        self.exchange("second", status=Exchange.Status.OK, reply="r2")
        self.assertEqual(history_for(self.exchange("current")), [("second", "r2")])
