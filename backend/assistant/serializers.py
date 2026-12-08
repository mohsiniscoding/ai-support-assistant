from django.conf import settings
from django.db.models import Q
from rest_framework import serializers

from companies.models import Company, Guideline
from retrieval.models import GuidelineChunk

from .models import Conversation, Exchange


class ChatRequestSerializer(serializers.Serializer):
    company_id = serializers.IntegerField()
    conversation_id = serializers.IntegerField(required=False, allow_null=True)
    message = serializers.CharField(max_length=settings.MAX_MESSAGE_CHARS)


class CompanyRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ["id", "name"]


class GuidelineRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Guideline
        fields = ["id", "version", "filename"]


def searched_chunks(exchanges) -> dict:
    """The chunks that searched exchanges were given, in one query, keyed by
    (guideline id, position). Exchanges that got the whole file need none."""
    wanted: dict[int, set[int]] = {}
    for exchange in exchanges:
        if exchange.context_mode == "retrieved" and exchange.chunk_positions:
            wanted.setdefault(exchange.guideline_id, set()).update(
                exchange.chunk_positions
            )
    if not wanted:
        return {}
    match = Q()
    for guideline_id, positions in wanted.items():
        match |= Q(guideline_id=guideline_id, position__in=positions)
    chunks = GuidelineChunk.objects.filter(match).only(
        "guideline_id", "position", "heading", "text"
    )
    return {(c.guideline_id, c.position): c for c in chunks}


class ExchangeSerializer(serializers.ModelSerializer):
    """Expects exchanges_with_details(), which adds chunks_total. Pass
    searched_chunks() in the context when serializing many exchanges, so the
    chunks load in one query instead of one per exchange."""

    guideline = GuidelineRefSerializer(read_only=True)
    chunks_used = serializers.SerializerMethodField()
    chunks_total = serializers.IntegerField(read_only=True)
    searched = serializers.SerializerMethodField()

    class Meta:
        model = Exchange
        fields = [
            "id",
            "status",
            "error",
            "customer_message",
            "reply",
            "steps",
            "citations",
            "verified",
            "needs_escalation",
            "context_mode",
            "chunks_used",
            "chunks_total",
            "searched",
            "guideline",
            "model",
            "latency_ms",
            "created_at",
        ]

    def get_chunks_used(self, exchange):
        # Chunks are packed sections, so they are not the file's section count.
        # The full file uses all of them; retrieval uses the top few.
        if exchange.context_mode == "full":
            return exchange.chunks_total
        if exchange.context_mode == "retrieved":
            return len(exchange.chunk_positions)
        return None

    def get_searched(self, exchange):
        # The sections search sent to the AI, so the agent can check its reply
        # (or its "the guidelines don't cover this") against them.
        if exchange.context_mode != "retrieved":
            return []
        chunks = self.context.get("searched_chunks")
        if chunks is None:
            chunks = searched_chunks([exchange])
        found = (
            chunks.get((exchange.guideline_id, p)) for p in exchange.chunk_positions
        )
        return [
            {"position": c.position, "heading": c.heading, "text": c.text}
            for c in found
            if c is not None
        ]


class ConversationListSerializer(serializers.ModelSerializer):
    """Expects conversations_for(), which adds the annotations."""

    company = CompanyRefSerializer(read_only=True)
    preview = serializers.CharField(read_only=True)
    exchange_count = serializers.IntegerField(read_only=True)
    last_activity = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Conversation
        fields = [
            "id",
            "company",
            "preview",
            "exchange_count",
            "created_at",
            "last_activity",
        ]


class ConversationDetailSerializer(ConversationListSerializer):
    exchanges = ExchangeSerializer(many=True, read_only=True)

    class Meta(ConversationListSerializer.Meta):
        fields = [*ConversationListSerializer.Meta.fields, "exchanges"]
