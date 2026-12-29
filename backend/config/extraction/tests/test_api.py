from datetime import timedelta
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from celery.exceptions import Reject
from django.test import Client
from django.utils import timezone
from kombu.exceptions import OperationalError as BrokerError

from extraction.llm import ExtractionError, TemporaryError, Usage
from extraction.models import ExtractionRun
from extraction.tasks import draft_protocol
from protocols.models import Protocol

# transaction=True so on_commit callbacks run; Celery then runs the task inline.
pytestmark = pytest.mark.django_db(transaction=True)

DRAFT = "extraction.tasks.llm.draft_configuration"


def url(protocol_id: int) -> str:
    return f"/api/protocols/{protocol_id}/drafts"


def latest_of(client: Client, protocol: Protocol, which: str = "latest") -> Any:
    return client.get(f"{url(protocol.pk)}/latest").json()[which]


def test_draft_is_saved_with_the_rules_verdict(
    client: Client, protocol: Protocol, create: MagicMock
) -> None:
    assert latest_of(client, protocol) is None

    response = client.post(url(protocol.pk))

    assert response.status_code == 202
    latest = latest_of(client, protocol)
    assert latest["id"] == response.json()["id"]
    assert latest["status"] == "succeeded"
    assert latest["configuration"]["readout"]["wavelength"]["value"] == 450
    # The sample's quotes aren't in this protocol, and the rules say so.
    assert "source.quote" in {problem["code"] for problem in latest["problems"]}
    assert latest["model"] == "gpt-6-luna"
    assert latest["prompt_version"] == "v1"
    assert (latest["input_tokens"], latest["output_tokens"]) == (1200, 340)
    assert latest["duration_ms"] >= 0


def test_unknown_protocol_is_404(client: Client) -> None:
    assert client.post(url(999)).status_code == 404
    assert client.get(f"{url(999)}/latest").status_code == 404


def test_text_must_be_ready(client: Client, protocol: Protocol) -> None:
    Protocol.objects.update(status=Protocol.Status.EXTRACTING)

    response = client.post(url(protocol.pk))

    assert response.status_code == 409
    assert not ExtractionRun.objects.exists()


def test_only_one_draft_at_a_time(client: Client, protocol: Protocol, create: MagicMock) -> None:
    ExtractionRun.objects.create(protocol=protocol, status="running")

    response = client.post(url(protocol.pk))

    assert response.status_code == 409
    assert "already" in response.json()["detail"]
    create.assert_not_called()


def test_a_run_that_lost_its_worker_does_not_block_forever(
    client: Client, protocol: Protocol, create: MagicMock
) -> None:
    lost = ExtractionRun.objects.create(protocol=protocol, status="running")
    ExtractionRun.objects.update(updated_at=timezone.now() - timedelta(hours=1))

    # The screen only offers a new draft once it sees that this one has ended.
    assert latest_of(client, protocol)["status"] == "failed"
    assert client.post(url(protocol.pk)).status_code == 202
    assert latest_of(client, protocol)["id"] != lost.pk


def test_broker_down_is_reported(client: Client, protocol: Protocol) -> None:
    with patch("extraction.tasks.draft_protocol.delay", side_effect=BrokerError):
        assert client.post(url(protocol.pk)).status_code == 202

    latest = latest_of(client, protocol)
    assert (latest["status"], latest["configuration"]) == ("failed", None)
    assert "could not be started" in latest["error"]


def test_temporary_errors_are_retried(client: Client, protocol: Protocol) -> None:
    with patch(DRAFT, side_effect=[TemporaryError("Busy."), ExtractionError("Stop.")]) as draft:
        client.post(url(protocol.pk))

    assert draft.call_count == 2
    assert ExtractionRun.objects.get().error == "Stop."


def test_fails_with_a_reason_after_the_last_retry(client: Client, protocol: Protocol) -> None:
    with patch(DRAFT, side_effect=TemporaryError("Busy.")) as draft:
        client.post(url(protocol.pk))

    run = ExtractionRun.objects.get()
    assert draft.call_count == 4
    assert (run.status, run.error) == ("failed", "Busy. Try again later.")


def test_unexpected_errors_do_not_leave_it_running(client: Client, protocol: Protocol) -> None:
    with patch(DRAFT, side_effect=MemoryError):
        client.post(url(protocol.pk))

    assert ExtractionRun.objects.get().status == ExtractionRun.Status.FAILED


def test_interrupted_run_is_failed_not_paid_for_twice(
    protocol: Protocol, create: MagicMock
) -> None:
    run = ExtractionRun.objects.create(protocol=protocol, status="running", prompt_version="v1")

    draft_protocol.delay(run.pk)
    draft_protocol.delay(999)  # deleted meanwhile

    run.refresh_from_db()
    assert run.status == ExtractionRun.Status.FAILED
    create.assert_not_called()


def test_a_failed_draft_does_not_hide_the_last_good_one(
    client: Client, protocol: Protocol, create: MagicMock
) -> None:
    good = client.post(url(protocol.pk)).json()["id"]
    usage = Usage("gpt-6-luna", 900, 32_000, 5000)
    with patch(DRAFT, side_effect=ExtractionError("Cut off.", usage)):
        client.post(url(protocol.pk))

    latest = latest_of(client, protocol)
    assert (latest["status"], latest["output_tokens"]) == ("failed", 32_000)  # it was paid for
    assert latest_of(client, protocol, "last_successful")["id"] == good


def test_retry_that_cannot_be_queued_fails(client: Client, protocol: Protocol) -> None:
    with (
        patch(DRAFT, side_effect=TemporaryError("Busy.")),
        patch("extraction.tasks.draft_protocol.retry", side_effect=Reject("no broker")),
    ):
        client.post(url(protocol.pk))

    assert latest_of(client, protocol)["error"] == "Busy. Try again later."
