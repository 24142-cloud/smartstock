"""Read-only checks used by the health endpoint."""

import redis
from django.conf import settings
from django.db import connection
from django.db.utils import Error as DatabaseError

REDIS_TIMEOUT_SECONDS = 2


def database_is_up() -> bool:
    """True when PostgreSQL answers ``SELECT 1``."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            return cursor.fetchone() == (1,)
    except DatabaseError:
        return False


def redis_is_up() -> bool:
    """True when Redis (Celery broker, cache) answers ``PING``."""
    client = redis.Redis.from_url(
        settings.REDIS_URL,
        socket_connect_timeout=REDIS_TIMEOUT_SECONDS,
        socket_timeout=REDIS_TIMEOUT_SECONDS,
    )
    try:
        return bool(client.ping())
    except redis.RedisError:
        return False
    finally:
        client.close()
