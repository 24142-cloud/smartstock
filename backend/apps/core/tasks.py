"""Celery tasks of the core app."""

from celery import shared_task


@shared_task(name="core.ping")
def ping() -> str:
    """Diagnostic task: proves a worker consumes the queue (``core.ping`` → ``"pong"``)."""
    return "pong"
