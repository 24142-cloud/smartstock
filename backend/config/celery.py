"""Celery application: broker and result backend in Redis, configuration from Django
settings (``CELERY_*``), tasks discovered in every installed app's ``tasks.py``."""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("smartstock")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
