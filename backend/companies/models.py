from django.conf import settings
from django.db import models
from django.db.models.functions import Lower


class Company(models.Model):
    # Each agent sees and manages only the companies they created.
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.CASCADE, related_name="companies"
    )
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "companies"
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "owner",
                name="unique_company_name_per_owner",
                violation_error_message="You already have a company with this name.",
            ),
        ]

    def __str__(self):
        return self.name

    @property
    def current_guideline(self):
        return self.guidelines.order_by("-version").first()


class Guideline(models.Model):
    """One uploaded guidelines file. Replacing a file adds a new version."""

    company = models.ForeignKey(Company, models.CASCADE, related_name="guidelines")
    filename = models.CharField(max_length=255)
    content = models.TextField()
    version = models.PositiveIntegerField()
    # Sum of the chunks' estimates, used to decide full file or retrieval.
    token_estimate = models.PositiveIntegerField(default=0)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        models.SET_NULL,
        null=True,
        blank=True,
        related_name="guidelines",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "version"], name="unique_guideline_version"
            ),
        ]

    def __str__(self):
        return f"{self.company} v{self.version}"
