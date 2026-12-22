from typing import cast

from celery import Task

from apps.core.tasks import ping

# Celery's decorators are typed loosely (``Any | Proxy``); the cast documents what ping is.
task = cast(Task, ping)


def test_ping_returns_pong() -> None:
    assert task.apply().get() == "pong"


def test_ping_runs_eagerly_in_tests() -> None:
    assert task.delay().get(timeout=1) == "pong"
