"""One call to the model: a protocol's pages in, a draft configuration out. No database here."""

import json
import time
from dataclasses import dataclass
from typing import Any, cast

import openai
from django.conf import settings
from openai.types.shared_params import Reasoning
from pydantic import ValidationError

from configurations.schema import Configuration

from .parsing import add_parsed, without_fields
from .prompts import Prompt, user_message

TIMEOUT_SECONDS = 180
# Reasoning counts too. The longest ground truth configuration is about 3,000 tokens.
MAX_OUTPUT_TOKENS = 32_000


@dataclass(frozen=True)
class Usage:
    model: str
    input_tokens: int
    output_tokens: int  # includes reasoning
    duration_ms: int


class ExtractionError(Exception):
    """No draft could be made. The message is shown to the reviewer.

    `usage` is set if the model did answer, since an unusable answer costs money too.
    """

    def __init__(self, message: str, usage: Usage | None = None) -> None:
        super().__init__(message)
        self.usage = usage


class TemporaryError(ExtractionError):
    """Trying again may work: a timeout, a rate limit or a problem on the provider's side."""


@dataclass(frozen=True)
class Draft:
    configuration: Configuration
    prompt_version: str
    usage: Usage


def schema_for(prompt: Prompt) -> dict[str, Any]:
    """The JSON schema the answer must fit."""
    return without_fields(Configuration.model_json_schema(), prompt.parsed_fields)


def draft_configuration(pages: dict[int, str], prompt: Prompt) -> Draft:
    """Raises TemporaryError if it's worth trying again, or ExtractionError if not."""
    if not settings.OPENAI_API_KEY:
        raise ExtractionError("OPENAI_API_KEY is not set, so no draft can be made.")
    # Celery does the retrying, so that each attempt is visible.
    client = openai.OpenAI(api_key=settings.OPENAI_API_KEY, timeout=TIMEOUT_SECONDS, max_retries=0)
    started = time.monotonic()
    try:
        response = client.responses.create(
            model=settings.EXTRACTION_MODEL,
            instructions=prompt.instructions,
            input=user_message(pages),
            reasoning=cast(Reasoning, {"effort": settings.EXTRACTION_REASONING_EFFORT}),
            text={
                "format": {
                    "type": "json_schema",
                    "name": "configuration",
                    "strict": True,
                    "schema": schema_for(prompt),
                }
            },
            max_output_tokens=MAX_OUTPUT_TOKENS,
            store=False,
        )
    except openai.APITimeoutError as exc:
        raise TemporaryError("The AI model took too long to answer.") from exc
    except openai.RateLimitError as exc:
        if exc.type == "insufficient_quota":
            raise ExtractionError("The OpenAI account has no credit left.") from exc
        raise TemporaryError("The AI model is receiving too many requests.") from exc
    except (openai.APIConnectionError, openai.InternalServerError) as exc:
        raise TemporaryError("The AI model can't be reached.") from exc
    except openai.AuthenticationError as exc:
        raise ExtractionError("OpenAI rejected the API key.") from exc
    except openai.APIStatusError as exc:
        if exc.status_code in (408, 409):  # the SDK counts these as worth retrying too
            raise TemporaryError("The AI model can't be reached.") from exc
        raise ExtractionError("OpenAI rejected the request.") from exc
    except openai.APIError as exc:
        raise ExtractionError("OpenAI rejected the request.") from exc
    duration_ms = round((time.monotonic() - started) * 1000)

    tokens = response.usage
    usage = Usage(
        model=response.model,
        input_tokens=tokens.input_tokens if tokens else 0,
        output_tokens=tokens.output_tokens if tokens else 0,
        duration_ms=duration_ms,
    )
    _check_complete(response, usage)
    try:
        answer = json.loads(response.output_text)
        add_parsed(answer, pages, prompt.parsed_fields)
        # Not model_validate: strict mode only accepts JSON's types from JSON.
        configuration = Configuration.model_validate_json(json.dumps(answer))
    except (ValidationError, ValueError, KeyError, TypeError, AttributeError) as exc:
        message = "The AI model's answer didn't match the expected format."
        raise ExtractionError(message, usage) from exc
    return Draft(configuration, prompt.version, usage)


def _check_complete(response: Any, usage: Usage) -> None:
    if response.status == "incomplete":
        raise ExtractionError("The AI model's answer was cut off.", usage)
    if response.error and response.error.code in ("server_error", "rate_limit_exceeded"):
        raise TemporaryError("The AI model had a problem while answering.", usage)
    if response.status != "completed":
        raise ExtractionError("The AI model didn't finish its answer.", usage)
    for item in response.output:
        for part in getattr(item, "content", None) or []:
            if part.type == "refusal":
                raise ExtractionError("The AI model refused to read this protocol.", usage)
