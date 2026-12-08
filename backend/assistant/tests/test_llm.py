from types import SimpleNamespace
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase, override_settings
from google.genai import errors

from assistant.llm import (
    FakeProvider,
    GeminiProvider,
    LLMError,
    PromptTooLong,
    Suggestion,
    get_provider,
)

VALID = Suggestion(
    reply="Hello [Name]", steps=["Check tracking"], citations=[], needs_escalation=True
)


def response(
    parsed=VALID, text=None, finish="STOP", block=None, usage=(100, 20, 5, 40)
):
    prompt, out, thoughts, cached = usage
    return SimpleNamespace(
        parsed=parsed,
        text=text if text is not None else (parsed.model_dump_json() if parsed else ""),
        prompt_feedback=SimpleNamespace(block_reason=block) if block else None,
        candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name=finish))],
        usage_metadata=SimpleNamespace(
            prompt_token_count=prompt,
            candidates_token_count=out,
            thoughts_token_count=thoughts,
            cached_content_token_count=cached,
        ),
    )


class StubModels:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result, error, []

    def generate_content(self, *, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        if self.error:
            raise self.error
        return self.result


def provider(models):
    return GeminiProvider(
        api_key="unused",
        model="gemini-test",
        timeout_seconds=45,
        max_output_tokens=2048,
        client=SimpleNamespace(models=models),
    )


class GeminiProviderTests(SimpleTestCase):
    def test_sends_history_as_alternating_turns_with_the_schema(self):
        models = StubModels(response())
        provider(models).suggest(
            "SYSTEM", [("first question", "first reply")], "follow-up"
        )
        call = models.calls[0]
        self.assertEqual([c.role for c in call["contents"]], ["user", "model", "user"])
        self.assertIn(
            "<customer_message>\nfirst question", call["contents"][0].parts[0].text
        )
        self.assertEqual(call["contents"][1].parts[0].text, "first reply")
        self.assertIn("follow-up", call["contents"][2].parts[0].text)
        self.assertEqual(call["config"].system_instruction, "SYSTEM")
        self.assertIs(call["config"].response_schema, Suggestion)
        self.assertEqual(call["config"].response_mime_type, "application/json")
        self.assertEqual(call["config"].max_output_tokens, 2048)

    def test_thinking_level_is_sent_only_when_set(self):
        models = StubModels(response())
        provider(models).suggest("S", [], "hi")
        self.assertIsNone(models.calls[0]["config"].thinking_config)
        low = GeminiProvider(
            api_key="unused",
            model="m",
            timeout_seconds=45,
            max_output_tokens=10,
            thinking_level="LOW",
            client=SimpleNamespace(models=models),
        )
        low.suggest("S", [], "hi")
        self.assertEqual(
            models.calls[1]["config"].thinking_config.thinking_level, "LOW"
        )

    def test_returns_the_suggestion_and_token_counts(self):
        result = provider(StubModels(response())).suggest("S", [], "hi")
        self.assertEqual(result.suggestion, VALID)
        self.assertEqual(result.model, "gemini-test")
        self.assertEqual(
            (result.input_tokens, result.output_tokens, result.cached_tokens),
            (100, 25, 40),
        )

    def test_parses_the_text_when_the_sdk_did_not(self):
        result = provider(
            StubModels(response(parsed=None, text=VALID.model_dump_json()))
        ).suggest("S", [], "hi")
        self.assertEqual(result.suggestion, VALID)

    def test_unexpected_format(self):
        with self.assertRaisesMessage(LLMError, "unexpected format"):
            provider(StubModels(response(parsed=None, text='{"reply": 1}'))).suggest(
                "S", [], "hi"
            )

    def test_cut_off_and_blocked_replies(self):
        with self.assertRaisesMessage(LLMError, "cut off"):
            provider(StubModels(response(finish="MAX_TOKENS"))).suggest("S", [], "hi")
        with self.assertRaisesMessage(LLMError, "blocked the reply (SAFETY)"):
            provider(StubModels(response(finish="SAFETY"))).suggest("S", [], "hi")
        with self.assertRaisesMessage(LLMError, "blocked the request"):
            provider(StubModels(response(block="OTHER"))).suggest("S", [], "hi")

    def test_api_errors(self):
        too_long = errors.ClientError(
            400,
            {
                "error": {
                    "message": "The input token count exceeds the maximum",
                    "status": "INVALID_ARGUMENT",
                }
            },
        )
        with self.assertRaises(PromptTooLong):
            provider(StubModels(error=too_long)).suggest("S", [], "hi")
        unavailable = errors.ServerError(
            503, {"error": {"message": "overloaded", "status": "UNAVAILABLE"}}
        )
        with self.assertRaisesMessage(
            LLMError, "The AI request failed (503 UNAVAILABLE)"
        ):
            provider(StubModels(error=unavailable)).suggest("S", [], "hi")

    def test_busy_model_falls_back_to_the_fallback_model(self):
        class BusyThenOk(StubModels):
            def generate_content(self, *, model, contents, config):
                self.calls.append({"model": model})
                if model == "gemini-test":
                    raise errors.ServerError(
                        503,
                        {"error": {"message": "high demand", "status": "UNAVAILABLE"}},
                    )
                return response()

        models = BusyThenOk()
        gemini = GeminiProvider(
            api_key="unused",
            model="gemini-test",
            timeout_seconds=45,
            max_output_tokens=10,
            fallback_model="gemini-backup",
            client=SimpleNamespace(models=models),
        )
        result = gemini.suggest("S", [], "hi")
        self.assertEqual(
            [c["model"] for c in models.calls], ["gemini-test", "gemini-backup"]
        )
        self.assertEqual(result.model, "gemini-backup")

    def test_timeout_falls_back_and_fails_clearly_without_a_fallback(self):
        import httpx2

        class SlowThenOk(StubModels):
            def generate_content(self, *, model, contents, config):
                self.calls.append({"model": model})
                if model == "gemini-test":
                    raise httpx2.ReadTimeout("slow")
                return response()

        with_fallback = GeminiProvider(
            api_key="unused",
            model="gemini-test",
            timeout_seconds=45,
            max_output_tokens=10,
            fallback_model="gemini-backup",
            client=SimpleNamespace(models=SlowThenOk()),
        )
        self.assertEqual(with_fallback.suggest("S", [], "hi").model, "gemini-backup")
        with self.assertRaisesMessage(LLMError, "took too long"):
            provider(SlowThenOk()).suggest("S", [], "hi")

    def test_other_errors_do_not_use_the_fallback(self):
        bad_request = errors.ClientError(
            400, {"error": {"message": "bad schema", "status": "INVALID_ARGUMENT"}}
        )
        models = StubModels(error=bad_request)
        gemini = GeminiProvider(
            api_key="unused",
            model="gemini-test",
            timeout_seconds=45,
            max_output_tokens=10,
            fallback_model="gemini-backup",
            client=SimpleNamespace(models=models),
        )
        with self.assertRaisesMessage(LLMError, "400 INVALID_ARGUMENT"):
            gemini.suggest("S", [], "hi")
        self.assertEqual([c["model"] for c in models.calls], ["gemini-test"])

    def test_client_has_a_timeout_and_retries(self):
        with mock.patch("google.genai.Client") as client_class:
            GeminiProvider(
                api_key="key", model="m", timeout_seconds=45, max_output_tokens=10
            )
        options = client_class.call_args.kwargs["http_options"]
        self.assertEqual(options.timeout, 45_000)
        self.assertEqual(options.retry_options.attempts, 2)

    def test_missing_key(self):
        with self.assertRaisesMessage(LLMError, "GEMINI_API_KEY is not set"):
            GeminiProvider(
                api_key="", model="m", timeout_seconds=45, max_output_tokens=10
            )


class ProviderChoiceTests(SimpleTestCase):
    def test_tests_use_the_fake_provider(self):
        self.assertEqual(settings.LLM_PROVIDER, "fake")
        self.assertIsInstance(get_provider(), FakeProvider)

    @override_settings(LLM_PROVIDER="gemini", GEMINI_API_KEY="key")
    def test_gemini_provider(self):
        with mock.patch("google.genai.Client"):
            self.assertIsInstance(get_provider(), GeminiProvider)

    def test_fake_provider_quotes_the_guidelines(self):
        result = FakeProvider().suggest(
            "Rules\n<guidelines>\n1. Billing\nApproach to solve:\n"
            "- Refund duplicate charges.\n</guidelines>",
            [],
            "hi",
        )
        self.assertEqual(result.suggestion.citations[0].section, "1. Billing")
        self.assertEqual(
            result.suggestion.citations[0].quote, "Refund duplicate charges."
        )
