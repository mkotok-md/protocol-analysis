from django.conf import settings
from django.db import connection
from redis import Redis
from redis.exceptions import RedisError

from .schemas import ComponentStatus


def check_database() -> ComponentStatus:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception as exc:  # noqa: BLE001 - any failure means "down"
        return ComponentStatus(ok=False, detail=type(exc).__name__)
    return ComponentStatus(ok=True, detail=connection.vendor)


def check_redis() -> ComponentStatus:
    url: str = settings.REDIS_URL
    if not url:
        return ComponentStatus(ok=False, detail="REDIS_URL is not set")
    try:
        with Redis.from_url(url, socket_connect_timeout=1, socket_timeout=1) as client:
            client.ping()
    except (RedisError, ValueError) as exc:  # ValueError: malformed URL
        return ComponentStatus(ok=False, detail=type(exc).__name__)
    return ComponentStatus(ok=True, detail="ping ok")
