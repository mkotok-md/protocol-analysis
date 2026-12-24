from typing import Annotated, Any

from ninja import ModelSchema, Schema
from pydantic import Field, HttpUrl

from .models import Protocol, ProtocolPage


class ProtocolIn(Schema):
    source_url: HttpUrl
    title: Annotated[str, Field(max_length=255)] = ""


class ProtocolOut(ModelSchema):
    status: Protocol.Status

    class Meta:
        model = Protocol
        fields = [
            "id",
            "title",
            "source_url",
            "original_filename",
            "size_bytes",
            "error",
            "created_at",
        ]


class ProtocolPageOut(ModelSchema):
    class Meta:
        model = ProtocolPage
        fields = ["page_number", "text"]


class ProtocolDetailOut(ProtocolOut):
    pages: list[ProtocolPageOut]


class ErrorOut(Schema):
    detail: str


class InvalidOut(Schema):
    """422: a sentence about the PDF, or Ninja's list of invalid fields."""

    detail: str | list[dict[str, Any]]
