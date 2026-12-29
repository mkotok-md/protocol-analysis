from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import Router, Status
from ninja.errors import HttpError

from protocols.models import Protocol
from protocols.schemas import ErrorOut

from .models import ExtractionRun
from .schemas import DraftOut, DraftsOut
from .services import AlreadyRunningError, NotReadyError, fail_abandoned, start_run

# Public until the app has a login, like the protocols. Each POST costs money.
router = Router(auth=None)


@router.post("/{int:protocol_id}/drafts", response={202: DraftOut, 404: ErrorOut, 409: ErrorOut})
def create_draft(request: HttpRequest, protocol_id: int) -> Status[ExtractionRun]:
    """Start drafting a configuration in the background."""
    protocol = get_object_or_404(Protocol, pk=protocol_id)
    try:
        run = start_run(protocol)
    except (NotReadyError, AlreadyRunningError) as exc:
        raise HttpError(409, str(exc)) from exc
    return Status(202, run)


@router.get("/{int:protocol_id}/drafts/latest", response={200: DraftsOut, 404: ErrorOut})
def get_latest_drafts(request: HttpRequest, protocol_id: int) -> dict[str, ExtractionRun | None]:
    """The newest draft, whatever its status, and the newest one that succeeded."""
    protocol = get_object_or_404(Protocol, pk=protocol_id)
    fail_abandoned(protocol)
    succeeded = protocol.drafts.filter(status=ExtractionRun.Status.SUCCEEDED)
    return {"latest": protocol.drafts.first(), "last_successful": succeeded.first()}
