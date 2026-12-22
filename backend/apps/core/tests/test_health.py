import pytest
import redis
from pytest_django import Settings
from rest_framework.test import APIClient

from apps.core import selectors

pytestmark = pytest.mark.django_db

URL = "/api/v1/health/"


@pytest.fixture
def redis_up(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(selectors, "redis_is_up", lambda: True)


@pytest.mark.usefixtures("redis_up")
def test_health_ok_without_authentication(api_client: APIClient) -> None:
    response = api_client.get(URL)

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "redis": "ok"}


def test_health_503_when_redis_is_down(
    api_client: APIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(selectors, "redis_is_up", lambda: False)

    response = api_client.get(URL)

    assert response.status_code == 503
    assert response.json() == {
        "type": "service_unavailable",
        "detail": "Service temporairement indisponible.",
        "errors": {"redis": ["Redis injoignable."]},
    }


@pytest.mark.usefixtures("redis_up")
def test_health_503_when_database_is_down(
    api_client: APIClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(selectors, "database_is_up", lambda: False)

    response = api_client.get(URL)

    assert response.status_code == 503
    assert response.json()["errors"] == {"database": ["Base de données injoignable."]}


def test_database_is_up_against_real_database() -> None:
    assert selectors.database_is_up() is True


def test_database_is_up_false_on_database_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from django.db import connection
    from django.db.utils import OperationalError

    def broken_cursor() -> None:
        raise OperationalError("connexion refusée")

    monkeypatch.setattr(connection, "cursor", broken_cursor)

    assert selectors.database_is_up() is False


def test_redis_is_up_true_when_ping_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(redis.Redis, "ping", lambda self: True)

    assert selectors.redis_is_up() is True


def test_redis_is_up_false_when_unreachable(settings: Settings) -> None:
    settings.REDIS_URL = "redis://127.0.0.1:1/0"

    assert selectors.redis_is_up() is False
