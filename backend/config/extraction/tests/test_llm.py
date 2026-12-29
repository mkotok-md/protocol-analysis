import json
from typing import Any
from unittest.mock import MagicMock

import httpx2
import openai
import pytest
from pytest_django import Settings

from configurations.schema import Configuration
from extraction.llm import ExtractionError, TemporaryError, draft_configuration
from extraction.prompts import FULL, REDUCED

from .conftest import response

PAGES = {2: "Read at 450 nm", 1: "Coat a 96-well plate"}
REQUEST = httpx2.Request("POST", "https://api.openai.com/v1/responses")


def status_error(cls: type[openai.APIStatusError], status: int, kind: str) -> openai.APIStatusError:
    reply = httpx2.Response(status, request=REQUEST)
    return cls("message", response=reply, body={"type": kind, "code": kind})


def test_whole_protocol_is_sent_once_with_page_numbers(create: MagicMock) -> None:
    draft = draft_configuration(PAGES, FULL)

    create.assert_called_once()
    sent = create.call_args.kwargs
    assert sent["input"] == "=== Page 1 ===\nCoat a 96-well plate\n\n=== Page 2 ===\nRead at 450 nm"
    assert sent["model"] == "gpt-6-luna"
    assert sent["store"] is False
    assert sent["text"]["format"]["strict"] is True
    assert (draft.usage.model, draft.prompt_version) == ("gpt-6-luna", "v1")
    assert (draft.usage.input_tokens, draft.usage.output_tokens) == (1200, 340)


def test_schema_meets_what_structured_outputs_requires() -> None:
    def check(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object":
                assert node["additionalProperties"] is False
                assert set(node["required"]) == set(node["properties"])
            for value in node.values():
                check(value)
        elif isinstance(node, list):
            for value in node:
                check(value)

    check(Configuration.model_json_schema())


def test_parsed_fields_are_not_asked_for_but_are_filled_in(
    create: MagicMock, answer: dict[str, Any]
) -> None:
    for step in answer["steps"]:
        del step["order"]
    create.return_value = response(json.dumps(answer))

    draft = draft_configuration(PAGES, REDUCED)

    schema = create.call_args.kwargs["text"]["format"]["schema"]
    assert "order" not in schema["$defs"]["Step"]["properties"]
    assert "order" not in schema["$defs"]["Step"]["required"]
    orders = [step.order.value for step in draft.configuration.steps if step.order]
    assert orders == list(range(1, len(answer["steps"]) + 1))


@pytest.mark.parametrize(
    ("error", "expected", "message"),
    [
        (openai.APITimeoutError(REQUEST), TemporaryError, "too long"),
        (openai.APIConnectionError(request=REQUEST), TemporaryError, "can't be reached"),
        (status_error(openai.InternalServerError, 500, "server_error"), TemporaryError, "reached"),
        (status_error(openai.RateLimitError, 429, "requests"), TemporaryError, "too many requests"),
        (status_error(openai.RateLimitError, 429, "insufficient_quota"), ExtractionError, "credit"),
        (status_error(openai.APIStatusError, 408, "timeout"), TemporaryError, "reached"),
        (status_error(openai.AuthenticationError, 401, "invalid"), ExtractionError, "API key"),
        (status_error(openai.BadRequestError, 400, "invalid"), ExtractionError, "rejected the req"),
    ],
)
def test_api_errors(
    create: MagicMock, error: Exception, expected: type[Exception], message: str
) -> None:
    create.side_effect = error

    with pytest.raises(ExtractionError, match=message) as caught:
        draft_configuration(PAGES, FULL)

    assert type(caught.value) is expected


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        (response("{", status="incomplete"), "cut off"),
        (response("", status="failed"), "didn't finish"),
        (response(refusal="No."), "refused"),
        (response("not json"), "expected format"),
        (response("[]"), "expected format"),
        (response('{"assay": null}'), "expected format"),
    ],
)
def test_unusable_answers_are_not_retried(create: MagicMock, reply: Any, message: str) -> None:
    create.return_value = reply

    with pytest.raises(ExtractionError, match=message) as caught:
        draft_configuration(PAGES, FULL)

    assert not isinstance(caught.value, TemporaryError)
    assert caught.value.usage and caught.value.usage.output_tokens == 340


def test_provider_failure_inside_an_answer_is_retried(create: MagicMock) -> None:
    create.return_value = response(status="failed", error="server_error")

    with pytest.raises(TemporaryError):
        draft_configuration(PAGES, FULL)


def test_missing_key_is_explained_without_a_call(create: MagicMock, settings: Settings) -> None:
    settings.OPENAI_API_KEY = ""

    with pytest.raises(ExtractionError, match="OPENAI_API_KEY"):
        draft_configuration(PAGES, FULL)

    create.assert_not_called()
