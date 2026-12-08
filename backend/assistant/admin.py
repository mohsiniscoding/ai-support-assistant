from django.contrib import admin

from .models import Conversation, Exchange


class ExchangeInline(admin.StackedInline):
    model = Exchange
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ["id", "company", "created_by", "created_at"]
    list_filter = ["company"]
    list_select_related = ["company", "created_by"]
    inlines = [ExchangeInline]
