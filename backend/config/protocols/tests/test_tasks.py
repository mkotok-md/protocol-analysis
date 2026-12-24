from collections.abc import Callable
from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command

from protocols.models import Protocol
from protocols.pdf import _clean
from protocols.services import create_protocol
from protocols.storage import StorageError
from protocols.tasks import extract_protocol_text

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def protocol(make_pdf: Callable[..., bytes]) -> Protocol:
    file = SimpleUploadedFile("a.pdf", make_pdf("one", "two"))
    protocol = create_protocol(file, "https://example.com/a")
    protocol.refresh_from_db()
    return protocol


def test_running_again_replaces_the_pages(protocol: Protocol) -> None:
    extract_protocol_text.delay(protocol.pk)

    protocol.refresh_from_db()
    assert protocol.status == Protocol.Status.EXTRACTED
    assert list(protocol.pages.values_list("page_number", flat=True)) == [1, 2]


def test_storage_errors_are_retried(protocol: Protocol, make_pdf: Callable[..., bytes]) -> None:
    results = [StorageError("blip"), make_pdf("recovered")]
    with patch("protocols.tasks.storage.get_pdf", side_effect=results):
        extract_protocol_text.delay(protocol.pk)

    protocol.refresh_from_db()
    assert protocol.status == Protocol.Status.EXTRACTED
    assert protocol.pages.get().text.strip() == "recovered"


def test_storage_down_fails_after_the_last_retry(protocol: Protocol) -> None:
    with patch("protocols.tasks.storage.get_pdf", side_effect=StorageError("down")) as get_pdf:
        extract_protocol_text.delay(protocol.pk)

    protocol.refresh_from_db()
    assert get_pdf.call_count == 4
    assert protocol.status == Protocol.Status.FAILED
    assert "could not be read" in protocol.error


def test_unexpected_errors_do_not_leave_it_extracting(protocol: Protocol) -> None:
    with patch("protocols.tasks.extract_pages", side_effect=MemoryError):
        extract_protocol_text.delay(protocol.pk)

    protocol.refresh_from_db()
    assert protocol.status == Protocol.Status.FAILED


def test_interrupted_run_is_marked_failed_not_repeated(protocol: Protocol) -> None:
    Protocol.objects.update(status=Protocol.Status.EXTRACTING)  # as a killed worker leaves it

    extract_protocol_text.delay(protocol.pk)

    protocol.refresh_from_db()
    assert protocol.status == Protocol.Status.FAILED
    assert "interrupted" in protocol.error


def test_deleted_protocol_is_ignored() -> None:
    extract_protocol_text.delay(999)


def test_clean_removes_what_postgres_cannot_store() -> None:
    assert _clean("a\x00b\ud800") == "ab?"


def test_seed_loads_one_sample_even_when_run_twice() -> None:
    call_command("seed_protocols")
    call_command("seed_protocols")

    protocol = Protocol.objects.get()
    assert protocol.status == Protocol.Status.EXTRACTED
    assert protocol.pages.count() == 3
    assert "450 nm" in protocol.pages.get(page_number=3).text


def test_seed_replaces_a_failed_sample() -> None:
    call_command("seed_protocols")
    Protocol.objects.update(status=Protocol.Status.FAILED)

    call_command("seed_protocols")

    assert Protocol.objects.filter(status=Protocol.Status.EXTRACTED).count() == 1


def test_seed_explains_when_s3_is_down() -> None:
    with (
        patch("protocols.services.storage.put_pdf", side_effect=StorageError("refused")),
        pytest.raises(CommandError, match="LocalStack"),
    ):
        call_command("seed_protocols")
