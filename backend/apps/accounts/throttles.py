"""Rate limits of the endpoints that check a password (``endpoints.md`` § 2).

``auth/login/``: 5 attempts per minute per client IP and 10 per account;
``auth/change-password/``: 5 per minute per account.
"""

from collections.abc import Mapping

from rest_framework.request import Request
from rest_framework.throttling import SimpleRateThrottle, UserRateThrottle
from rest_framework.views import APIView

from apps.accounts.models import User


class LoginRateThrottle(SimpleRateThrottle):
    """Keyed by IP even for a signed-in caller, so one address cannot try passwords faster
    by changing accounts. Counters live in the shared Redis cache."""

    scope = "login"

    def get_cache_key(self, request: Request, view: APIView) -> str:
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class LoginEmailRateThrottle(SimpleRateThrottle):
    """10 attempts per minute per account, whatever the IP.

    The client IP reaches Django through ``X-Forwarded-For``; when the web app is exposed
    without a reverse proxy that rewrites that header, a client can change it at will.
    This second limit keeps password guessing on one account slow in every deployment.
    """

    scope = "login_email"

    def get_cache_key(self, request: Request, view: APIView) -> str | None:
        data = request.data
        email = data.get("email") if isinstance(data, Mapping) else None
        if not isinstance(email, str) or not email.strip():
            return None
        # Keyed on the account the login would reach (same lookup as authentication), so
        # spellings that differ only by case share one counter.
        pk = User.objects.filter(email__iexact=email.strip()).values_list("pk", flat=True).first()
        ident = f"user-{pk}" if pk is not None else f"email-{email.strip().casefold()}"
        return self.cache_format % {"scope": self.scope, "ident": ident}


class PasswordChangeRateThrottle(UserRateThrottle):
    """5 attempts per minute per account on ``auth/change-password/``.

    The view checks the current password: with a stolen session, the global per-user
    limit would let a script guess it far faster than the login form allows.
    """

    scope = "password_change"
