from django.urls import path

from .views import ChatView, ConversationDetailView, ConversationListView, RetryView

urlpatterns = [
    path("chat/", ChatView.as_view(), name="chat"),
    path("exchanges/<int:pk>/retry/", RetryView.as_view(), name="exchange-retry"),
    path("conversations/", ConversationListView.as_view(), name="conversation-list"),
    path(
        "conversations/<int:pk>/",
        ConversationDetailView.as_view(),
        name="conversation-detail",
    ),
]
