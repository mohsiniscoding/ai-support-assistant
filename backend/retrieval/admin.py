from django.contrib import admin

from .models import GuidelineChunk


@admin.register(GuidelineChunk)
class GuidelineChunkAdmin(admin.ModelAdmin):
    list_display = ["guideline", "position", "heading", "token_estimate"]
    list_filter = ["guideline__company"]
    list_select_related = ["guideline__company"]
    search_fields = ["heading", "text"]
    exclude = ["embedding"]  # 768 numbers are not useful to read

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
