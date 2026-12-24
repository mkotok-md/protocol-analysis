from typing import Literal

from ninja import Schema


class ComponentStatus(Schema):
    ok: bool
    detail: str


class HealthOut(Schema):
    status: Literal["ok", "degraded"]
    database: ComponentStatus
    redis: ComponentStatus
