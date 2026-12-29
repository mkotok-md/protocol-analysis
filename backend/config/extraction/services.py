import logging
from dataclasses import asdict
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from kombu.exceptions import OperationalError as BrokerError

from configurations.rules import check_configuration
from protocols.models import Protocol

from .llm import Draft, Usage
from .models import ExtractionRun
from .prompts import DEFAULT

logger = logging.getLogger(__name__)

# Longer than every retry together, so an active run this old has lost its worker.
ABANDONED_AFTER = timedelta(minutes=20)


class NotReadyError(Exception):
    """The protocol has no text to draft from."""


class AlreadyRunningError(Exception):
    pass


def fail_abandoned(protocol: Protocol) -> None:
    """End runs that lost their worker, so that they don't block new ones."""
    protocol.drafts.filter(
        status__in=ExtractionRun.ACTIVE, updated_at__lt=timezone.now() - ABANDONED_AFTER
    ).update(status=ExtractionRun.Status.FAILED, error="The draft was interrupted. Try again.")


def start_run(protocol: Protocol) -> ExtractionRun:
    """Queue a draft. Raises NotReadyError or AlreadyRunningError."""
    if protocol.status != Protocol.Status.EXTRACTED:
        raise NotReadyError("This protocol's text isn't ready yet.")
    fail_abandoned(protocol)
    try:
        with transaction.atomic():
            run = ExtractionRun.objects.create(
                protocol=protocol,
                model=settings.EXTRACTION_MODEL,
                prompt_version=DEFAULT.version,
            )
    except IntegrityError as exc:
        raise AlreadyRunningError("A draft is already being made for this protocol.") from exc
    transaction.on_commit(lambda: _queue(run))
    return run


def _queue(run: ExtractionRun) -> None:
    from .tasks import draft_protocol  # tasks.py imports this module

    try:
        draft_protocol.delay(run.pk)
    except BrokerError:
        logger.exception("Could not queue extraction run %s", run.pk)
        mark_failed(run, "The draft could not be started. Try again.")


def pages_of(protocol: Protocol) -> dict[int, str]:
    return dict(protocol.pages.values_list("page_number", "text"))


def mark(run: ExtractionRun, status: ExtractionRun.Status) -> None:
    run.status = status
    run.save(update_fields=["status", "updated_at"])


def mark_failed(run: ExtractionRun, reason: str, usage: Usage | None = None) -> None:
    run.status = ExtractionRun.Status.FAILED
    run.error = reason
    _set_usage(run, usage)
    run.save()


def _set_usage(run: ExtractionRun, usage: Usage | None) -> None:
    if usage:
        run.model = usage.model
        run.input_tokens = usage.input_tokens
        run.output_tokens = usage.output_tokens
        run.duration_ms = usage.duration_ms


def save_draft(run: ExtractionRun, draft: Draft, pages: dict[int, str]) -> None:
    """Save a draft together with what the rules say about it."""
    run.configuration = draft.configuration.model_dump(mode="json")
    run.problems = [asdict(p) for p in check_configuration(draft.configuration, pages)]
    run.prompt_version = draft.prompt_version
    _set_usage(run, draft.usage)
    run.status = ExtractionRun.Status.SUCCEEDED
    run.save()
