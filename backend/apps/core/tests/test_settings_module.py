from django.conf import settings


def test_suite_runs_with_test_settings() -> None:
    assert settings.SETTINGS_MODULE == "config.settings.test"
    assert settings.CELERY_TASK_ALWAYS_EAGER is True
