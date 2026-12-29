import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from openai.types.responses import Response

import configurations
from protocols.models import Protocol, ProtocolPage

SAMPLE = Path(configurations.__file__).parent / "tests" / "data" / "sample_elisa.json"


def response(
    text: str = "", *, status: str = "completed", refusal: str = "", error: str = ""
) -> Response:
    """An answer from the API with only what llm.py reads."""
    part: dict[str, Any] | None = {"type": "refusal", "refusal": refusal} if refusal else None
    content = part or {"type": "output_text", "text": text, "annotations": []}
    return Response.model_validate(
        {
            "id": "resp_test",
            "object": "response",
            "created_at": 0,
            "model": "gpt-6-luna",
            "status": status,
            "error": {"code": error, "message": "message"} if error else None,
            "output": [
                {
                    "id": "msg_test",
                    "type": "message",
                    "role": "assistant",
                    "status": "completed",
                    "content": [content],
                }
            ],
            "parallel_tool_calls": False,
            "tool_choice": "auto",
            "tools": [],
            "usage": {
                "input_tokens": 1200,
                "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0},
                "output_tokens": 340,
                "output_tokens_details": {"reasoning_tokens": 40},
                "total_tokens": 1540,
            },
        }
    )


@pytest.fixture
def answer() -> dict[str, Any]:
    result: dict[str, Any] = json.loads(SAMPLE.read_text())
    return result


@pytest.fixture
def create(answer: dict[str, Any]) -> Iterator[MagicMock]:
    """Stands in for the API call. Answers with the sample configuration."""
    with patch("openai.resources.responses.Responses.create") as mock:
        mock.return_value = response(json.dumps(answer))
        yield mock


@pytest.fixture
def protocol() -> Protocol:
    """A protocol whose text has been extracted, without going through S3."""
    protocol = Protocol.objects.create(
        title="ELISA",
        source_url="https://example.com/a",
        original_filename="a.pdf",
        s3_key="a.pdf",
        size_bytes=1,
        status=Protocol.Status.EXTRACTED,
    )
    ProtocolPage.objects.create(protocol=protocol, page_number=1, text="Coat a 96-well plate")
    ProtocolPage.objects.create(protocol=protocol, page_number=2, text="Read at 450 nm")
    return protocol
