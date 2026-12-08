from django.contrib import admin

from .models import Company, Guideline


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ["name", "owner", "description", "created_at"]
    list_filter = ["owner"]
    list_select_related = ["owner"]
    search_fields = ["name", "owner__username"]


@admin.register(Guideline)
class GuidelineAdmin(admin.ModelAdmin):
    list_display = ["company", "version", "filename", "uploaded_by", "created_at"]
    list_filter = ["company"]
    list_select_related = ["company", "uploaded_by"]

    # Past exchanges point at a version, so its content must not change.
    def has_change_permission(self, request, obj=None):
        return False
