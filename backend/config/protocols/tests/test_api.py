from collections.abc import Callable
from typing import Any
from unittest.mock import patch

import boto3
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from kombu.exceptions import OperationalError as BrokerError
from pytest_django import Settings

from protocols.models import Protocol, ProtocolPage
from protocols.storage import StorageError

# transaction=True so on_commit callbacks run; Celery then runs the task inline.
pytestmark = pytest.mark.django_db(transaction=True)

URL = "/api/protocols"
SOURCE = "https://www.protocols.io/view/elisa-abc123"
MakePdf = Callable[..., bytes]
S3Keys = Callable[[], list[str]]


def upload(client: Client, data: bytes, name: str = "elisa.pdf", **fields: str) -> Any:
    file = SimpleUploadedFile(name, data, "application/pdf")
    return client.post(URL, {"file": file, "source_url": SOURCE, **fields})


def assert_nothing_saved(s3_keys: S3Keys) -> None:
    assert not Protocol.objects.exists()
    assert s3_keys() == []


def test_valid_pdf_is_stored_and_its_text_saved_by_page(client: Client, make_pdf: MakePdf) -> None:
    pdf = make_pdf("Coat the plate", "Read at 450 nm")

    response = upload(client, pdf, title="My ELISA")

    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "My ELISA"
    assert body["source_url"] == SOURCE
    assert body["original_filename"] == "elisa.pdf"

    protocol = Protocol.objects.get(pk=body["id"])
    stored = boto3.client("s3").get_object(Bucket="protocols-test", Key=protocol.s3_key)
    assert stored["Body"].read() == pdf
    assert protocol.source_url == SOURCE

    detail = client.get(f"{URL}/{protocol.pk}").json()
    assert detail["status"] == "extracted"
    assert detail["error"] == ""
    assert [(p["page_number"], p["text"].strip()) for p in detail["pages"]] == [
        (1, "Coat the plate"),
        (2, "Read at 450 nm"),
    ]


def test_title_defaults_to_the_file_name(client: Client, make_pdf: MakePdf) -> None:
    assert upload(client, make_pdf("text"), name="il-6 kit.pdf").json()["title"] == "il-6 kit"


def test_non_pdf_is_rejected_even_when_named_pdf(client: Client, s3_keys: S3Keys) -> None:
    response = upload(client, b"just some text")

    assert response.status_code == 415
    assert response.json() == {"detail": "This file is not a PDF."}
    assert_nothing_saved(s3_keys)


def test_oversized_file_is_rejected(client: Client, settings: Settings, s3_keys: S3Keys) -> None:
    settings.PROTOCOL_MAX_UPLOAD_MB = 1

    response = upload(client, b"%PDF-" + b"0" * 1024 * 1024)

    assert response.status_code == 413
    assert response.json() == {"detail": "This file is too large. The limit is 1 MB."}
    assert_nothing_saved(s3_keys)


def test_text_free_pdf_ends_as_failed_with_a_reason(client: Client, make_pdf: MakePdf) -> None:
    response = upload(client, make_pdf("", ""))

    assert response.status_code == 201
    detail = client.get(f"{URL}/{response.json()['id']}").json()
    assert detail["status"] == "failed"
    assert detail["error"] == "No text found in this PDF. It may be a scan."
    assert detail["pages"] == []


def test_damaged_pdf_is_rejected(client: Client, s3_keys: S3Keys) -> None:
    response = upload(client, b"%PDF-1.7\ngarbage")

    assert response.status_code == 422
    assert response.json() == {"detail": "This PDF is damaged and can't be read."}
    assert_nothing_saved(s3_keys)


def test_pdf_with_a_broken_page_count_is_rejected(
    client: Client, make_pdf: MakePdf, s3_keys: S3Keys
) -> None:
    pdf = make_pdf("text")
    assert b"/Count 1" in pdf

    response = upload(client, pdf.replace(b"/Count 1", b"/Count -"))

    assert response.status_code == 422
    assert_nothing_saved(s3_keys)


def test_password_protected_pdf_is_rejected(
    client: Client, make_pdf: MakePdf, s3_keys: S3Keys
) -> None:
    response = upload(client, make_pdf("secret", password="pw"))

    assert response.status_code == 422
    assert "password-protected" in response.json()["detail"]
    assert_nothing_saved(s3_keys)


@pytest.mark.parametrize("source_url", ["", "not a url", "javascript:alert(1)"])
def test_source_url_must_be_http(
    client: Client, make_pdf: MakePdf, s3_keys: S3Keys, source_url: str
) -> None:
    response = upload(client, make_pdf("text"), source_url=source_url)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "source_url"
    assert_nothing_saved(s3_keys)


def test_file_is_required(client: Client) -> None:
    assert client.post(URL, {"source_url": SOURCE}).status_code == 422


def test_storage_down_saves_nothing(client: Client, make_pdf: MakePdf) -> None:
    with patch("protocols.services.storage.put_pdf", side_effect=StorageError("refused")):
        response = upload(client, make_pdf("text"))

    assert response.status_code == 503
    assert "storage is unavailable" in response.json()["detail"]
    assert not Protocol.objects.exists()


def test_failed_insert_leaves_no_file_in_s3(
    client: Client, make_pdf: MakePdf, s3_keys: S3Keys
) -> None:
    client.raise_request_exception = False
    with patch("protocols.services.Protocol.objects.create", side_effect=RuntimeError("db")):
        response = upload(client, make_pdf("text"))

    assert response.status_code == 500
    assert s3_keys() == []


def test_broker_down_marks_the_protocol_failed(client: Client, make_pdf: MakePdf) -> None:
    with patch("protocols.tasks.extract_protocol_text.delay", side_effect=BrokerError("down")):
        response = upload(client, make_pdf("text"))

    assert response.status_code == 201
    assert response.json()["status"] == "failed"
    assert "could not be started" in response.json()["error"]


def test_list_is_paginated_newest_first(client: Client, make_pdf: MakePdf) -> None:
    for title in ("first", "second", "third"):
        upload(client, make_pdf("text"), title=title)

    body = client.get(URL, {"limit": 2}).json()

    assert body["count"] == 3
    assert [item["title"] for item in body["items"]] == ["third", "second"]
    assert body["items"][0]["status"] == "extracted"
    assert "pages" not in body["items"][0]


def test_unknown_protocol_is_404(client: Client) -> None:
    assert client.get(f"{URL}/999").status_code == 404


def test_blank_pages_keep_their_number(client: Client, make_pdf: MakePdf) -> None:
    upload(client, make_pdf("one", "", "three"))

    pages = ProtocolPage.objects.values_list("page_number", "text")
    assert [(number, text.strip()) for number, text in pages] == [
        (1, "one"),
        (2, ""),
        (3, "three"),
    ]
