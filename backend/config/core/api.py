from django.http import HttpRequest
from ninja import Router, Status

from .schemas import HealthOut
from .services import check_database, check_redis

router = Router()


@router.get("/health", response={200: HealthOut, 503: HealthOut}, auth=None)
def health(request: HttpRequest) -> Status[HealthOut]:
    """Report whether the database and Redis are reachable. Public, for probes."""
    database = check_database()
    redis = check_redis()
    healthy = database.ok and redis.ok
    body = HealthOut(status="ok" if healthy else "degraded", database=database, redis=redis)
    return Status(200 if healthy else 503, body)
