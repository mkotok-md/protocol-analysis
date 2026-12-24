from django.db.models import QuerySet
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import File, Form, Router, Status, UploadedFile
from ninja.errors import HttpError
from ninja.pagination import paginate

from .models import Protocol
from .pdf import PdfError
from .schemas import ErrorOut, InvalidOut, ProtocolDetailOut, ProtocolIn, ProtocolOut
from .services import FileTooLargeError, NotAPdfError, create_protocol
from .storage import StorageError

# Public until the app has a login; PTCL-7 needs to know who approves a draft.
router = Router(auth=None)


@router.post(
    "",
    response={201: ProtocolOut, 413: ErrorOut, 415: ErrorOut, 422: InvalidOut, 503: ErrorOut},
)
def upload_protocol(
    request: HttpRequest, file: File[UploadedFile], payload: Form[ProtocolIn]
) -> Status[Protocol]:
    """Store a protocol PDF and start extracting its text in the background."""
    try:
        protocol = create_protocol(file, str(payload.source_url), payload.title)
    except FileTooLargeError as exc:
        raise HttpError(413, str(exc)) from exc
    except NotAPdfError as exc:
        raise HttpError(415, str(exc)) from exc
    except PdfError as exc:
        raise HttpError(422, str(exc)) from exc
    except StorageError as exc:
        raise HttpError(503, "File storage is unavailable. Try again later.") from exc
    return Status(201, protocol)


@router.get("", response=list[ProtocolOut])
@paginate
def list_protocols(request: HttpRequest) -> QuerySet[Protocol]:
    """Protocols, newest first."""
    return Protocol.objects.all()


@router.get("/{int:protocol_id}", response=ProtocolDetailOut)
def get_protocol(request: HttpRequest, protocol_id: int) -> Protocol:
    """One protocol with its text by page."""
    return get_object_or_404(Protocol.objects.prefetch_related("pages"), pk=protocol_id)
