from django.db import models


class Protocol(models.Model):
    """An uploaded protocol PDF. The file is in S3; its text is in ProtocolPage."""

    class Status(models.TextChoices):
        UPLOADED = "uploaded"
        EXTRACTING = "extracting"
        EXTRACTED = "extracted"
        FAILED = "failed"

    title = models.CharField(max_length=255)
    # The public page the PDF came from, not its S3 location.
    source_url = models.URLField(max_length=2083)
    original_filename = models.CharField(max_length=255)
    s3_key = models.CharField(max_length=255, unique=True)
    size_bytes = models.PositiveBigIntegerField()
    status = models.CharField(max_length=20, choices=Status, default=Status.UPLOADED)
    # Why the status is "failed", in words a reviewer understands. Empty otherwise.
    error = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return self.title


class ProtocolPage(models.Model):
    protocol = models.ForeignKey(Protocol, on_delete=models.CASCADE, related_name="pages")
    page_number = models.PositiveIntegerField(help_text="1-based, as in a PDF viewer.")
    text = models.TextField(blank=True)

    class Meta:
        ordering = ["page_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["protocol", "page_number"], name="protocol_page_number_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(page_number__gte=1), name="protocol_page_number_from_1"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.protocol_id} p.{self.page_number}"
