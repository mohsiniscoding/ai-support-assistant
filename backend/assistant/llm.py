"""Ask the AI for a suggested reply.

Everything else calls get_provider(); nothing outside this module knows
which AI provider is used.
"""

import re
import time
from dataclasses import dataclass
from typing import Protocol

from django.conf import settings
from pydantic import BaseModel, ValidationError

from .prompts import customer_turn
from .verification import MIN_QUOTE_WORDS


class Citation(BaseModel):
    section: str
    quote: str


class Suggestion(BaseModel):
    reply: str
    steps: list[str]
    citations: list[Citation]
    needs_escalation: bool
    # A greeting or a message too vague to act on: the reply asks what the
    # customer needs, so there is nothing to cite and nothing to escalate.
    asks_for_details: bool = False


@dataclass
class LLMResult:
    suggestion: Suggestion
    model: str
    input_tokens: int = 0
    output_tokens: int = 0  # includes thinking tokens, which are billed as output
    cached_tokens: int = 0
    latency_ms: int = 0


class LLMError(Exception):
    """No usable suggestion. The message is safe to show to the agent."""


class PromptTooLong(LLMError):
    pass


class Provider(Protocol):
    def suggest(
        self, system: str, history: list[tuple[str, str]], message: str
    ) -> LLMResult: ...


class GeminiProvider:
    BLOCKED = {"SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "MODEL_ARMOR"}

    def __init__(
        self,
        *,
        api_key,
        model,
        timeout_seconds,
        max_output_tokens,
        thinking_level="",
        fallback_model="",
        client=None,
    ):
        if client is None:
            if not api_key:
                raise LLMError("GEMINI_API_KEY is not set.")
            from google import genai
            from google.genai import types

            client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(
                    timeout=timeout_seconds * 1000,  # milliseconds
                    retry_options=types.HttpRetryOptions(
                        attempts=2, http_status_codes=[408, 429, 500, 502, 503, 504]
                    ),
                ),
            )
        self.client = client
        self.model = model
        self.max_output_tokens = max_output_tokens
        self.thinking_level = thinking_level
        # Used when the main model is overloaded (503), out of time (504) or
        # times out; Google rejects requests to busy models at peak times.
        self.fallback_model = fallback_model

    def suggest(self, system, history, message):
        from google.genai import errors, types

        contents = []
        for customer_message, reply in history:
            contents.append(
                types.Content(
                    role="user",
                    parts=[types.Part.from_text(text=customer_turn(customer_message))],
                )
            )
            contents.append(
                types.Content(role="model", parts=[types.Part.from_text(text=reply)])
            )
        contents.append(
            types.Content(
                role="user", parts=[types.Part.from_text(text=customer_turn(message))]
            )
        )

        config = types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_schema=Suggestion,
            max_output_tokens=self.max_output_tokens,
            # Empty means the model's default. Lower levels are faster and
            # cheaper; thinking tokens are billed as output.
            thinking_config=types.ThinkingConfig(thinking_level=self.thinking_level)
            if self.thinking_level
            else None,
        )
        models = [self.model] + ([self.fallback_model] if self.fallback_model else [])
        start = time.monotonic()
        for index, model in enumerate(models):
            is_last = index == len(models) - 1
            try:
                response = self.client.models.generate_content(
                    model=model, contents=contents, config=config
                )
                break
            except errors.APIError as exc:
                text = (exc.message or "").lower()
                if exc.code == 400 and re.search(r"token|too long|exceeds", text):
                    raise PromptTooLong(
                        "The prompt is too long for the AI model."
                    ) from exc
                if exc.code in (503, 504) and not is_last:
                    continue  # busy or out of time: try the fallback model
                raise LLMError(
                    f"The AI request failed ({exc.code} {exc.status})."
                ) from exc
            except Exception as exc:
                if not _is_timeout(exc):
                    raise
                if not is_last:
                    continue
                raise LLMError("The AI took too long to reply.") from exc
        latency_ms = int((time.monotonic() - start) * 1000)

        feedback = getattr(response, "prompt_feedback", None)
        if feedback and feedback.block_reason:
            raise LLMError(f"The AI blocked the request ({feedback.block_reason}).")
        candidates = response.candidates or []
        reason = candidates[0].finish_reason if candidates else None
        reason_name = getattr(reason, "name", str(reason or ""))
        if reason_name == "MAX_TOKENS":
            raise LLMError("The AI reply was cut off before it finished.")
        if reason_name in self.BLOCKED:
            raise LLMError(f"The AI blocked the reply ({reason_name}).")

        suggestion = response.parsed
        if not isinstance(suggestion, Suggestion):
            try:
                suggestion = Suggestion.model_validate_json(response.text or "")
            except ValidationError as exc:
                raise LLMError("The AI returned an unexpected format.") from exc

        usage = response.usage_metadata
        return LLMResult(
            suggestion=suggestion,
            model=model,
            input_tokens=(usage.prompt_token_count or 0) if usage else 0,
            output_tokens=(
                (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
            )
            if usage
            else 0,
            cached_tokens=(usage.cached_content_token_count or 0) if usage else 0,
            latency_ms=latency_ms,
        )


def _is_timeout(exc) -> bool:
    try:
        import httpx2
    except ImportError:  # older SDKs use httpx
        import httpx as httpx2
    return isinstance(exc, httpx2.TimeoutException | httpx2.ConnectError)


class FakeProvider:
    """Deterministic suggestions for tests and for running without a key.

    Cites the first guideline line that is guidance rather than a heading or
    label, so its quote is genuine and passes the check.
    """

    model = "fake"

    def suggest(self, system, history, message):
        guidelines = system.split("<guidelines>", 1)[-1].split("</guidelines>", 1)[0]
        lines = [line.strip() for line in guidelines.splitlines() if line.strip()]
        heading = lines[0].lstrip("# ") if lines else ""
        quote = next(
            (
                line.lstrip("-* ")
                for line in lines[1:]
                if not line.endswith(":") and len(line.split()) >= MIN_QUOTE_WORDS
            ),
            "",
        )
        return LLMResult(
            suggestion=Suggestion(
                reply="[Demo reply: no AI was called] Hello, thank you for your message.",
                steps=[
                    "Set LLM_PROVIDER=gemini and GEMINI_API_KEY for real suggestions."
                ],
                citations=[Citation(section=heading, quote=quote)] if quote else [],
                needs_escalation=not quote,
            ),
            model=self.model,
        )


def get_provider() -> Provider:
    if settings.LLM_PROVIDER == "fake":
        return FakeProvider()
    if settings.LLM_PROVIDER == "gemini":
        return GeminiProvider(
            api_key=settings.GEMINI_API_KEY,
            model=settings.LLM_MODEL,
            timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
            max_output_tokens=settings.LLM_MAX_OUTPUT_TOKENS,
            thinking_level=settings.LLM_THINKING_LEVEL,
            fallback_model=settings.LLM_FALLBACK_MODEL,
        )
    raise LLMError(f"Unknown LLM_PROVIDER: {settings.LLM_PROVIDER}")
