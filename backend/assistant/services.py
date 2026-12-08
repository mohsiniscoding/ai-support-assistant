"""Turn a saved customer message into a checked AI suggestion."""

import logging

from django.conf import settings
from django.db import transaction
from django.db.models import Count, IntegerField, Max, OuterRef, Subquery
from django.db.models.functions import Coalesce, Left

from retrieval.context import build_context, trim_history
from retrieval.models import GuidelineChunk

from .llm import LLMError, PromptTooLong, get_provider
from .models import Conversation, Exchange
from .prompts import system_prompt
from .verification import quality_problems

logger = logging.getLogger(__name__)


def history_for(exchange) -> list[tuple[str, str]]:
    """Earlier successful exchanges in the conversation, oldest first."""
    earlier = (
        exchange.conversation.exchanges.filter(
            status=Exchange.Status.OK, id__lt=exchange.id
        )
        .order_by("-created_at", "-id")
        .values_list("customer_message", "reply")[: settings.MAX_HISTORY_EXCHANGES]
    )
    return trim_history(list(reversed(earlier)))


def checked_suggestion(provider, company, context_text, history, message):
    """Ask once, check the answer, and retry once with the problems listed.

    Returns (result, problems, totals). Raises LLMError for AI failures.
    Shared by answer() and the evaluate_replies command, so evaluations
    measure what agents actually get.
    """
    totals = {
        "input_tokens": 0,
        "output_tokens": 0,
        "cached_tokens": 0,
        "latency_ms": 0,
    }

    def ask(problems=None):
        result = provider.suggest(
            system_prompt(company, context_text, problems), history, message
        )
        for field in totals:
            totals[field] += getattr(result, field)
        return result

    result = ask()
    problems = quality_problems(result.suggestion, context_text)
    if problems:
        # One corrective attempt; keep whichever answer has fewer problems.
        retry = ask(problems)
        retry_problems = quality_problems(retry.suggestion, context_text)
        if len(retry_problems) <= len(problems):
            result, problems = retry, retry_problems
    return result, problems, totals


def answer(exchange: Exchange) -> Exchange:
    """Ask the AI, check its answer, and save the result on the exchange.

    Never raises for AI problems: the exchange ends up "ok" (possibly
    unverified) or "failed" with an error the agent can read.
    """
    provider = get_provider()
    company = exchange.conversation.company.name
    message = exchange.customer_message
    history = history_for(exchange)
    previous = history[-1][0] if history else ""

    try:
        context = build_context(exchange.guideline, message, previous)
        try:
            result, problems, totals = checked_suggestion(
                provider, company, context.text, history, message
            )
        except PromptTooLong:
            # Shrink: half the chunks, half the history budget, then try once more.
            context = build_context(
                exchange.guideline,
                message,
                previous,
                force_retrieval=True,
                top_k=max(1, settings.RETRIEVAL_TOP_K // 2),
            )
            history = trim_history(history, settings.HISTORY_MAX_TOKENS // 2)
            result, problems, totals = checked_suggestion(
                provider, company, context.text, history, message
            )
    except LLMError as exc:
        logger.warning("AI suggestion failed for exchange %s: %s", exchange.pk, exc)
        exchange.status = Exchange.Status.FAILED
        exchange.error = str(exc)
        exchange.save()
        return exchange

    suggestion = result.suggestion
    exchange.reply = suggestion.reply
    exchange.steps = suggestion.steps
    exchange.citations = [c.model_dump() for c in suggestion.citations]
    exchange.needs_escalation = suggestion.needs_escalation
    exchange.verified = not problems
    exchange.context_mode = context.mode
    exchange.chunk_positions = context.chunk_positions
    exchange.model = result.model
    exchange.status = Exchange.Status.OK
    exchange.error = ""
    for field, value in totals.items():
        setattr(exchange, field, value)
    exchange.save()
    logger.info(
        "Exchange %s: %s, verified=%s, tokens in=%s cached=%s out=%s, %sms",
        exchange.pk,
        result.model,
        exchange.verified,
        exchange.input_tokens,
        exchange.cached_tokens,
        exchange.output_tokens,
        exchange.latency_ms,
    )
    return exchange


class NotRetryable(Exception):
    """Only failed exchanges can be asked again."""


def conversations_for(user):
    """The conversations this agent started, with what the history list shows.

    Every conversation and exchange lookup goes through here, so another
    agent's chats are never found (and give 404).
    """
    first = Exchange.objects.filter(conversation=OuterRef("pk")).order_by(
        "created_at", "id"
    )
    return (
        Conversation.objects.filter(created_by=user)
        .select_related("company")
        .annotate(
            preview=Subquery(
                first.annotate(text=Left("customer_message", 200)).values("text")[:1]
            ),
            exchange_count=Count("exchanges"),
            last_activity=Coalesce(Max("exchanges__created_at"), "created_at"),
        )
        .order_by("-last_activity", "-id")
    )


def exchanges_with_details():
    """Exchanges with their guideline (without its text) and its chunk count."""
    chunks = (
        GuidelineChunk.objects.filter(guideline=OuterRef("guideline"))
        .values("guideline")
        .annotate(total=Count("id"))
        .values("total")
    )
    return (
        Exchange.objects.select_related("guideline")
        .defer("guideline__content")
        .annotate(
            chunks_total=Coalesce(Subquery(chunks), 0, output_field=IntegerField())
        )
        .order_by("created_at", "id")
    )


def start_exchange(*, user, company, message, conversation=None) -> Exchange:
    """Save the message as pending against the latest guidelines, then answer it.

    The pending row is saved first, so a crash or timeout still leaves a
    record the agent can retry.
    """
    guideline = company.guidelines.order_by("-version").first()
    with transaction.atomic():
        if conversation is None:
            conversation = Conversation.objects.create(company=company, created_by=user)
        exchange = Exchange.objects.create(
            conversation=conversation, guideline=guideline, customer_message=message
        )
    return answer(exchange)


def retry_exchange(exchange: Exchange) -> Exchange:
    """Ask again for a failed exchange, with the guidelines version it used."""
    # Conditional update: two retries at once cannot both run.
    claimed = Exchange.objects.filter(
        pk=exchange.pk, status=Exchange.Status.FAILED
    ).update(status=Exchange.Status.PENDING, error="")
    if not claimed:
        raise NotRetryable("Only a failed reply can be retried.")
    exchange.refresh_from_db()
    return answer(exchange)
