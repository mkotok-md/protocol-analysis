import logging
from pathlib import PurePath
from typing import Any
from uuid import uuid4

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from kombu.exceptions import OperationalError as BrokerError

from . import storage
from .models import Protocol, ProtocolPage
from .pdf import check_pdf, looks_like_pdf

logger = logging.getLogger(__name__)


class FileTooLargeError(Exception):
    pass


class NotAPdfError(Exception):
    pass


def create_protocol(file: UploadedFile[Any], source_url: str, title: str = "") -> Protocol:
    """Check a PDF, store it in S3, save its record and queue text extraction.

    Raises FileTooLargeError, NotAPdfError, PdfError or StorageError; nothing is saved then.
    """
    limit_mb: int = settings.PROTOCOL_MAX_UPLOAD_MB
    size = file.size or 0
    if size > limit_mb * 1024 * 1024:
        raise FileTooLargeError(f"This file is too large. The limit is {limit_mb} MB.")
    data = file.read()
    if not looks_like_pdf(data):
        raise NotAPdfError("This file is not a PDF.")
    check_pdf(data)

    filename = (file.name or "protocol.pdf").replace("\x00", "")
    title = title.replace("\x00", "").strip() or PurePath(filename).stem
    key = f"protocols/{uuid4()}.pdf"
    storage.put_pdf(key, data)
    try:
        protocol = Protocol.objects.create(
            title=title,
            source_url=source_url,
            original_filename=filename,
            s3_key=key,
            size_bytes=size,
        )
    except Exception:
        _delete_orphan(key)
        raise

    transaction.on_commit(lambda: _queue_extraction(protocol))
    return protocol


def _delete_orphan(key: str) -> None:
    try:
        storage.delete_pdf(key)
    except storage.StorageError:
        logger.exception("Could not delete orphaned S3 object %s", key)


def _queue_extraction(protocol: Protocol) -> None:
    from .tasks import extract_protocol_text  # tasks.py imports this module

    try:
        extract_protocol_text.delay(protocol.pk)
    except BrokerError:
        logger.exception("Could not queue text extraction for protocol %s", protocol.pk)
        mark_failed(protocol, "Text extraction could not be started. Upload the file again.")


def mark_failed(protocol: Protocol, reason: str) -> None:
    protocol.status = Protocol.Status.FAILED
    protocol.error = reason
    protocol.save(update_fields=["status", "error", "updated_at"])


def mark_waiting(protocol: Protocol) -> None:
    """Back to "uploaded" while a retry is pending."""
    protocol.status = Protocol.Status.UPLOADED
    protocol.save(update_fields=["status", "updated_at"])


def mark_extracting(protocol: Protocol) -> None:
    protocol.status = Protocol.Status.EXTRACTING
    protocol.error = ""
    protocol.save(update_fields=["status", "error", "updated_at"])


@transaction.atomic
def save_pages(protocol: Protocol, pages: list[str]) -> None:
    """Replace the protocol's pages, so running extraction again is safe."""
    protocol.pages.all().delete()
    ProtocolPage.objects.bulk_create(
        ProtocolPage(protocol=protocol, page_number=number, text=text)
        for number, text in enumerate(pages, start=1)
    )
    protocol.status = Protocol.Status.EXTRACTED
    protocol.error = ""
    protocol.save(update_fields=["status", "error", "updated_at"])
