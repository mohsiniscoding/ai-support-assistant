from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from companies.services import companies_for

from .models import Exchange
from .serializers import (
    ChatRequestSerializer,
    ConversationDetailSerializer,
    ConversationListSerializer,
    ExchangeSerializer,
    searched_chunks,
)
from .services import (
    NotRetryable,
    conversations_for,
    exchanges_with_details,
    retry_exchange,
    start_exchange,
)


class Conflict(APIException):
    status_code = 409
    default_code = "conflict"


def exchange_response(exchange, status_code, **extra):
    exchange = exchanges_with_details().get(pk=exchange.pk)
    return Response(
        {**extra, "exchange": ExchangeSerializer(exchange).data}, status=status_code
    )


class ChatView(APIView):
    """Send a customer message and get the AI's suggestion.

    The exchange is always saved: an AI failure still returns 201, with
    status "failed" and an error, so the page can offer Retry.
    """

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "chat"

    def post(self, request):
        serializer = ChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        company = get_object_or_404(companies_for(request.user), pk=data["company_id"])
        if company.guidelines_version is None:
            raise ValidationError(
                {"company_id": ["Upload guidelines for this company first."]}
            )
        conversation = None
        if data.get("conversation_id"):
            conversation = get_object_or_404(
                conversations_for(request.user), pk=data["conversation_id"]
            )
            if conversation.company_id != company.pk:
                raise ValidationError(
                    {"conversation_id": ["This conversation is for another company."]}
                )
        exchange = start_exchange(
            user=request.user,
            company=company,
            message=data["message"],
            conversation=conversation,
        )
        return exchange_response(
            exchange, status.HTTP_201_CREATED, conversation_id=exchange.conversation_id
        )


class RetryView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "chat"

    def post(self, request, pk):
        exchange = get_object_or_404(
            Exchange.objects.filter(conversation__created_by=request.user), pk=pk
        )
        try:
            exchange = retry_exchange(exchange)
        except NotRetryable as exc:
            raise Conflict(str(exc)) from exc
        return exchange_response(
            exchange, status.HTTP_200_OK, conversation_id=exchange.conversation_id
        )


class HistoryPagination(PageNumberPagination):
    page_size = 20
    # ?page_size=50 for the History page's "Rows per page"; capped so one
    # request can't ask for every chat at once.
    page_size_query_param = "page_size"
    max_page_size = 100


class ConversationListView(generics.ListAPIView):
    serializer_class = ConversationListSerializer
    pagination_class = HistoryPagination

    def get_queryset(self):
        conversations = conversations_for(self.request.user)
        company = self.request.query_params.get("company")
        if company:
            if not company.isdigit():
                raise ValidationError({"company": ["Must be a company id."]})
            conversations = conversations.filter(company_id=company)
        return conversations


class ConversationDetailView(generics.RetrieveAPIView):
    serializer_class = ConversationDetailSerializer

    def get_queryset(self):
        return conversations_for(self.request.user).prefetch_related(
            Prefetch("exchanges", queryset=exchanges_with_details())
        )

    def get_serializer(self, conversation, **kwargs):
        # One query for every searched exchange's chunks, not one each.
        context = {
            **self.get_serializer_context(),
            "searched_chunks": searched_chunks(conversation.exchanges.all()),
        }
        return ConversationDetailSerializer(conversation, context=context, **kwargs)
