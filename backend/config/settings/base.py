"""Settings shared by every environment.

Every environment-specific value comes from environment variables (``.env`` in
development, read with django-environ). See ``.env.example`` at the repository root.
"""

from datetime import timedelta
from pathlib import Path

import environ
from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent.parent
REPO_DIR = BASE_DIR.parent

env = environ.Env(
    DJANGO_ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    DJANGO_CSRF_TRUSTED_ORIGINS=(list, []),
    CACHE_URL=(str, "locmemcache://"),
)
# Local runs read the repository's .env; containers receive the variables directly.
if (REPO_DIR / ".env").is_file():
    env.read_env(REPO_DIR / ".env")

SECRET_KEY = env.str("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS: list[str] = env.list("DJANGO_ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS: list[str] = env.list("DJANGO_CSRF_TRUSTED_ORIGINS")

# ─── Applications ─────────────────────────────────────────────────────
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
]
THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "drf_spectacular",
]
LOCAL_APPS = [
    "apps.core",
    "apps.accounts",
    "apps.catalog",
    "apps.inventory",
    "apps.analytics",
    "apps.dashboard",
    "apps.reports",
]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# ─── Database and cache ───────────────────────────────────────────────
DATABASES = {"default": env.db_url("DATABASE_URL")}
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DJANGO_CONN_MAX_AGE", default=60)
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Redis cache: shared rate-limiting counters across gunicorn workers.
CACHES = {"default": env.cache_url("CACHE_URL")}

# ─── Authentication ───────────────────────────────────────────────────
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ─── Internationalisation ─────────────────────────────────────────────
LANGUAGE_CODE = "fr"
LANGUAGES = [("fr", "Français")]
TIME_ZONE = "Africa/Nouakchott"
USE_I18N = True
USE_TZ = True

# ─── Static files (Django admin, served by whitenoise) ────────────────
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# ─── Django REST Framework ────────────────────────────────────────────
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["apps.core.permissions.IsAuthenticatedStaff"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "300/hour",
        # Per minute, not per hour: polling (an analytics run every 2 s, notifications
        # every 60 s) and a busy working session must never reach it; a script does.
        "user": "120/minute",
        "login": "5/minute",
        "login_email": "10/minute",
        "password_change": "5/minute",
    },
    # Requests come through the Next.js BFF, which forwards the browser's IP.
    "NUM_PROXIES": env.int("API_NUM_PROXIES", default=0),
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env.int("JWT_ACCESS_MINUTES", default=15)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env.int("JWT_REFRESH_DAYS", default=7)),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": False,
    "ALGORITHM": "HS256",
    "SIGNING_KEY": env.str("JWT_SIGNING_KEY", default="") or SECRET_KEY,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "SmartStock API",
    "DESCRIPTION": (
        "API REST de SmartStock : gestion des produits, des stocks, des commandes "
        "fournisseurs, des alertes et des analyses intelligentes (prévision de la demande, "
        "réapprovisionnement, détection d'anomalies, classification ABC/XYZ). "
        "Toutes les erreurs suivent le format {type, detail, errors}."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SCHEMA_PATH_PREFIX": r"/api/v1",
    "COMPONENT_SPLIT_REQUEST": True,
    "SERVE_PERMISSIONS": ["rest_framework.permissions.AllowAny"],
    "SERVE_AUTHENTICATION": [],
    # Named enums, so the generated TypeScript types stay readable and stable.
    "ENUM_NAME_OVERRIDES": {
        "AlertTypeEnum": "apps.inventory.models.AlertType",
        "NotificationKindEnum": "apps.inventory.serializers.NOTIFICATION_KINDS",
        "NotificationSeverityEnum": "apps.inventory.serializers.NOTIFICATION_SEVERITIES",
        "OrderStatusEnum": "apps.inventory.models.OrderStatus",
        "LeadTimeSourceEnum": "apps.inventory.serializers.LEAD_TIME_SOURCES",
        "ReportValueKindEnum": "apps.reports.serializers.KIND_CHOICES",
        "RunModuleEnum": "apps.analytics.models.RunModule",
        "RunStatusEnum": "apps.analytics.models.RunStatus",
        "AbcClassEnum": "apps.analytics.models.AbcClass",
        "XyzClassEnum": "apps.analytics.models.XyzClass",
        "DemandProfileEnum": "apps.analytics.models.DemandProfile",
        "TrendDirectionEnum": "apps.analytics.models.TrendDirection",
        "AnomalyKindEnum": "apps.analytics.models.AnomalyKind",
        "AnomalyStatusEnum": "apps.analytics.models.AnomalyStatus",
        "ReviewStatusEnum": "apps.analytics.serializers.REVIEW_STATUSES",
        "RiskLevelEnum": "apps.analytics.models.RiskLevel",
    },
}

# ─── Celery ───────────────────────────────────────────────────────────
# Redis: Celery broker and results; also checked by GET /api/v1/health/. The broker can be
# replaced (CELERY_BROKER_URL, e.g. RabbitMQ or a managed Redis): nothing depends on one host.
REDIS_URL = env.str("REDIS_URL", default="redis://localhost:6379/0")
CELERY_BROKER_URL = env.str("CELERY_BROKER_URL", default=REDIS_URL)
CELERY_RESULT_BACKEND = env.str("CELERY_RESULT_BACKEND", default=REDIS_URL)
CELERY_RESULT_EXPIRES = timedelta(hours=24)
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_WORKER_HIJACK_ROOT_LOGGER = False
# Nightly analytics: the whole chain at 02:00 (business time zone) by default; the task
# itself checks SystemSettings.nightly_analytics_enabled. Any cron expression works
# (ANALYTICS_NIGHTLY_CRON = "minute hour day month weekday").
ANALYTICS_NIGHTLY_CRON = env.str("ANALYTICS_NIGHTLY_CRON", default="0 2 * * *")
_cron = ANALYTICS_NIGHTLY_CRON.split()
CELERY_BEAT_SCHEDULE: dict[str, dict[str, object]] = {
    "nightly-analytics": {
        "task": "analytics.nightly",
        "schedule": crontab(
            minute=_cron[0],
            hour=_cron[1],
            day_of_month=_cron[2],
            month_of_year=_cron[3],
            day_of_week=_cron[4],
        ),
    },
    # The real demand of the forecast weeks that are over (prévu / réel, realized accuracy).
    "fill-forecast-actuals": {
        "task": "analytics.fill_forecast_actuals",
        "schedule": crontab(minute="30", hour="1"),
    },
}

# ─── Logging ──────────────────────────────────────────────────────────
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "plain"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
    },
}
