"""Replays real answers from OpenAI, so the tests cover its actual format without a key.

The request must match the recording exactly, so changing a prompt or the schema means recording
again. That costs a little:

    RECORD_OPENAI_KEY=<key> uv run pytest config/extraction/tests/test_recorded.py
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
import vcr
from pytest_django import Settings

from extraction.llm import ExtractionError, TemporaryError, draft_configuration
from extraction.prompts import FULL

CASSETTES = Path(__file__).parent / "cassettes"
KEY = os.environ.get("RECORD_OPENAI_KEY", "")
# Everything else is dropped: the key, the organization, cookies and request ids.
KEPT_HEADERS = {"content-type", "accept"}
PAGES = {1: "Made-up ELISA. Coat a 96-well plate with 100 µL per well of capture antibody."}


def _keep_headers(message: Any) -> dict[str, Any]:
    return {name: value for name, value in message.items() if name.lower() in KEPT_HEADERS}


def _clean_request(request: Any) -> Any:
    request.headers = _keep_headers(request.headers)
    return request


def _clean_response(response: dict[str, Any]) -> dict[str, Any]:
    # A compressed body couldn't be replayed or searched for private details.
    if any(name.lower() == "content-encoding" for name in response["headers"]):
        raise ValueError("The response is still compressed")
    return response | {"headers": _keep_headers(response["headers"])}


@contextmanager
def cassette(name: str) -> Iterator[None]:
    recorder = vcr.VCR(
        record_mode="all" if KEY else "none",
        match_on=["method", "uri", "body"],
        decode_compressed_response=True,
        before_record_request=_clean_request,
        before_record_response=_clean_response,
    )
    with recorder.use_cassette(str(CASSETTES / name)):
        yield


@pytest.fixture(autouse=True)
def key(settings: Settings) -> None:
    settings.OPENAI_API_KEY = KEY or "test"


@pytest.mark.skipif(bool(KEY), reason="can't be recorded again once the account has credit")
def test_no_credit_is_not_retried() -> None:
    with cassette("no_credit.yaml"), pytest.raises(ExtractionError, match="no credit") as caught:
        draft_configuration({1: "Read at 450 nm"}, FULL)

    assert not isinstance(caught.value, TemporaryError)


def test_recordings_hold_nothing_private() -> None:
    recordings = list(CASSETTES.glob("*.yaml"))
    assert recordings
    for path in recordings:
        text = path.read_text().lower()
        for private in (
            "sk-",
            "bearer",
            "authorization",
            "openai-organization",
            "org-",
            "proj_",
            "cookie",
            "!!binary",
        ):
            assert private not in text, f"{path.name} contains {private}"
