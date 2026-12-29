import logging
from typing import Any

from celery import Task, shared_task
from celery.exceptions import Reject

from . import llm
from .models import ExtractionRun
from .prompts import PROMPTS
from .services import mark, mark_failed, pages_of, save_draft

logger = logging.getLogger(__name__)

# In seconds. Rate limits count per minute, so the last wait outlasts one.
RETRY_WAITS = (10, 30, 65)


# The options are explained in protocols/tasks.py.
@shared_task(
    bind=True,
    max_retries=len(RETRY_WAITS),
    soft_time_limit=5 * 60,
    ignore_result=True,
    acks_late=True,
    reject_on_worker_lost=True,
)
def draft_protocol(self: Task[Any, Any], run_id: int) -> None:
    """Ask the model for a draft and check it. Errors end in "failed" with a reason."""
    run = ExtractionRun.objects.select_related("protocol").filter(pk=run_id).first()
    if run is None or run.status in (ExtractionRun.Status.SUCCEEDED, ExtractionRun.Status.FAILED):
        logger.warning("Extraction run %s is gone or already finished", run_id)
        return
    if run.status == ExtractionRun.Status.RUNNING:
        # An earlier attempt died part-way. Each attempt costs money, so let a person decide.
        logger.error("Extraction run %s was interrupted", run_id)
        mark_failed(run, "The draft was interrupted. Try again.")
        return

    try:
        mark(run, ExtractionRun.Status.RUNNING)
        pages = pages_of(run.protocol)
        save_draft(run, llm.draft_configuration(pages, PROMPTS[run.prompt_version]), pages)
    except llm.TemporaryError as exc:
        if self.request.retries < len(RETRY_WAITS):
            mark(run, ExtractionRun.Status.QUEUED)
            try:
                raise self.retry(exc=exc, countdown=RETRY_WAITS[self.request.retries]) from exc
            except Reject:  # the retry could not be queued
                logger.exception("Could not queue extraction run %s again", run_id)
        logger.exception("Extraction run %s failed after every retry", run_id)
        mark_failed(run, f"{exc} Try again later.", exc.usage)
    except llm.ExtractionError as exc:
        logger.exception("Extraction run %s failed", run_id)
        mark_failed(run, str(exc), exc.usage)
    except Exception:  # includes SoftTimeLimitExceeded
        logger.exception("Extraction run %s failed", run_id)
        mark_failed(run, "The draft failed unexpectedly.")
