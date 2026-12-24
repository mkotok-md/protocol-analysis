from unittest.mock import patch

import pytest
from django.test import Client
from pytest_django import Settings
from redis.exceptions import ConnectionError as RedisConnectionError

from core.schemas import ComponentStatus

REDIS_OK = ComponentStatus(ok=True, detail="ping ok")
REDIS_DOWN = ComponentStatus(ok=False, detail="ConnectionError")
DB_OK = ComponentStatus(ok=True, detail="sqlite")


@pytest.mark.django_db
def test_health_ok_when_database_and_redis_are_up(client: Client) -> None:
    with patch("core.api.check_redis", return_value=REDIS_OK):
        response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"]["ok"] is True
    assert body["redis"] == {"ok": True, "detail": "ping ok"}


@pytest.mark.django_db
def test_health_degraded_when_redis_is_down(client: Client) -> None:
    with patch("core.api.check_redis", return_value=REDIS_DOWN):
        response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["redis"]["ok"] is False


@pytest.mark.django_db
def test_health_degraded_when_database_is_down(client: Client) -> None:
    db_down = ComponentStatus(ok=False, detail="OperationalError")
    with (
        patch("core.api.check_database", return_value=db_down),
        patch("core.api.check_redis", return_value=REDIS_OK),
    ):
        response = client.get("/api/health")

    assert response.status_code == 503
    assert response.json()["database"] == {"ok": False, "detail": "OperationalError"}


def test_health_needs_no_login(client: Client) -> None:
    with (
        patch("core.api.check_database", return_value=DB_OK),
        patch("core.api.check_redis", return_value=REDIS_OK),
    ):
        response = client.get("/api/health")

    assert response.status_code == 200


def test_check_redis_reports_missing_url(settings: Settings) -> None:
    from core.services import check_redis

    settings.REDIS_URL = ""
    assert check_redis() == ComponentStatus(ok=False, detail="REDIS_URL is not set")


def test_check_redis_reports_connection_error(settings: Settings) -> None:
    from core.services import check_redis

    settings.REDIS_URL = "redis://localhost:6399/0"
    with patch("core.services.Redis.ping", side_effect=RedisConnectionError("refused")):
        assert check_redis() == ComponentStatus(ok=False, detail="ConnectionError")
