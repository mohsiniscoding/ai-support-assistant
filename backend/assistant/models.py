from django.conf import settings
from django.db import models


class Conversation(models.Model):
    company = models.ForeignKey(
        "companies.Company", models.CASCADE, related_name="conversations"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        models.SET_NULL,
        null=True,
        blank=True,
        related_name="conversations",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["company", "-created_at"])]

    def __str__(self):
        return f"Conversation #{self.pk} - {self.company}"


class Exchange(models.Model):
    """One customer message and the AI guidance for it."""

    class Status(models.TextChoices):
        PENDING = "pending"
        OK = "ok"
        FAILED = "failed"

    conversation = models.ForeignKey(
        Conversation, models.CASCADE, related_name="exchanges"
    )
    # RESTRICT: a guideline used in a chat cannot be deleted on its own,
    # but deleting its whole company still works. PROTECT would block both.
    guideline = models.ForeignKey(
        "companies.Guideline", models.RESTRICT, related_name="exchanges"
    )
    customer_message = models.TextField()
    reply = models.TextField(blank=True)
    steps = models.JSONField(default=list, blank=True)
    # [{"section": ..., "quote": ...}]; each quote is checked against the text sent.
    citations = models.JSONField(default=list, blank=True)
    verified = models.BooleanField(default=False)
    needs_escalation = models.BooleanField(default=False)
    # Whether the AI saw the whole file or retrieved chunks, and which ones.
    context_mode = models.CharField(
        max_length=10,
        choices=[("full", "Full file"), ("retrieved", "Retrieved chunks")],
        blank=True,
    )
    chunk_positions = models.JSONField(default=list, blank=True)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING
    )
    error = models.TextField(blank=True)
    model = models.CharField(max_length=100, blank=True)
    latency_ms = models.PositiveIntegerField(null=True, blank=True)
    # Totals across attempts, for cost tracking.
    input_tokens = models.PositiveIntegerField(null=True, blank=True)
    output_tokens = models.PositiveIntegerField(null=True, blank=True)
    cached_tokens = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"Exchange #{self.pk} ({self.status})"
