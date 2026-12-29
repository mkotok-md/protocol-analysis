from typing import Literal

from ninja import ModelSchema, Schema

from configurations.schema import Configuration

from .models import ExtractionRun


class ProblemOut(Schema):
    code: str
    field: str
    severity: Literal["error", "warning"]
    message: str


class DraftOut(ModelSchema):
    status: ExtractionRun.Status
    configuration: Configuration | None
    problems: list[ProblemOut]

    class Meta:
        model = ExtractionRun
        fields = [
            "id",
            "error",
            "model",
            "prompt_version",
            "input_tokens",
            "output_tokens",
            "duration_ms",
            "created_at",
        ]


class DraftsOut(Schema):
    latest: DraftOut | None
    # Differs from the latest while a new draft is being made, or if it failed.
    last_successful: DraftOut | None
