from django.db import models

from protocols.models import Protocol


class ExtractionRun(models.Model):
    """One attempt to draft a protocol's configuration, with the rules' verdict on it."""

    class Status(models.TextChoices):
        QUEUED = "queued"
        RUNNING = "running"
        SUCCEEDED = "succeeded"
        FAILED = "failed"

    ACTIVE = (Status.QUEUED, Status.RUNNING)

    protocol = models.ForeignKey(Protocol, on_delete=models.CASCADE, related_name="drafts")
    status = models.CharField(max_length=20, choices=Status, default=Status.QUEUED)
    # Why the status is "failed", in words a reviewer understands. Empty otherwise.
    error = models.TextField(blank=True, default="")
    model = models.CharField(max_length=100)
    prompt_version = models.CharField(max_length=20)
    # A configurations.schema.Configuration, and the RuleResults for it.
    configuration = models.JSONField(null=True)
    problems = models.JSONField(default=list)
    input_tokens = models.PositiveIntegerField(null=True)
    output_tokens = models.PositiveIntegerField(null=True, help_text="Includes reasoning.")
    duration_ms = models.PositiveIntegerField(
        null=True, help_text="The last answer only, without retries."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["protocol"],
                condition=models.Q(status__in=["queued", "running"]),
                name="extraction_one_active_run_per_protocol",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.protocol_id} {self.status}"
