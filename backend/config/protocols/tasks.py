import logging
from typing import Any

from celery import Task, shared_task

from . import storage
from .models import Protocol
from .pdf import PdfError, extract_pages
from .services import mark_extracting, mark_failed, mark_waiting, save_pages

logger = logging.getLogger(__name__)


# ignore_result: nobody reads it, and without it .delay() hangs when Redis is down.
# acks_late + reject_on_worker_lost: if the worker dies, the task is delivered again.
@shared_task(
    bind=True,
    max_retries=3,
    soft_time_limit=5 * 60,
    ignore_result=True,
    acks_late=True,
    reject_on_worker_lost=True,
)
def extract_protocol_text(self: Task[Any, Any], protocol_id: int) -> None:
    """Read a protocol's PDF from S3 and save its text by page.

    Errors end in "failed", so the UI doesn't wait forever.
    """
    protocol = Protocol.objects.filter(pk=protocol_id).first()
    if protocol is None:
        logger.warning("Protocol %s no longer exists; nothing to extract", protocol_id)
        return

    if protocol.status == Protocol.Status.EXTRACTING:
        # An earlier run died part-way. Don't try again: the PDF may be what killed it.
        logger.error("Text extraction for protocol %s was interrupted", protocol_id)
        mark_failed(protocol, "Text extraction was interrupted. Upload the file again.")
        return

    try:
        mark_extracting(protocol)
        save_pages(protocol, extract_pages(storage.get_pdf(protocol.s3_key)))
    except PdfError as exc:
        mark_failed(protocol, str(exc))
    except storage.StorageError as exc:
        if self.request.retries < (self.max_retries or 0):
            mark_waiting(protocol)
            raise self.retry(exc=exc, countdown=2**self.request.retries) from exc
        logger.exception("Could not read the PDF of protocol %s from S3", protocol_id)
        mark_failed(protocol, "The stored file could not be read. Upload the file again.")
    except Exception:  # includes SoftTimeLimitExceeded
        logger.exception("Text extraction failed for protocol %s", protocol_id)
        mark_failed(protocol, "Text extraction failed unexpectedly.")
