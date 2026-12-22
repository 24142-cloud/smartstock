"""Production settings: debug off, secure cookies, HSTS, gunicorn."""

from .base import *  # noqa: F403
from .base import SPECTACULAR_SETTINGS, env

DEBUG = False

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
SECURE_HSTS_SECONDS = env.int("DJANGO_SECURE_HSTS_SECONDS", default=31536000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
X_FRAME_OPTIONS = "DENY"

# API documentation is reserved to administrators in production.
SPECTACULAR_SETTINGS["SERVE_PERMISSIONS"] = ["apps.core.permissions.IsAdmin"]
SPECTACULAR_SETTINGS["SERVE_AUTHENTICATION"] = [
    "rest_framework_simplejwt.authentication.JWTAuthentication",
]
