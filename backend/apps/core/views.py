"""Health check and JSON 404 / 500 handlers for the API."""

from typing import Any

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views import defaults
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import selectors
from apps.core.exceptions import ServiceUnavailable, error_payload
from apps.core.messages import NOT_FOUND_MESSAGE, SERVER_ERROR_MESSAGE
from apps.core.serializers import ErrorSerializer, HealthSerializer


class HealthView(APIView):
    """Public health check used by the Docker healthcheck and monitoring."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = []

    @extend_schema(
        operation_id="health_check",
        summary="État du service (base de données et Redis)",
        description=(
            "Point de contrôle public, utilisé par le healthcheck Docker et la supervision. "
            "Répond 503 avec le détail par dépendance si PostgreSQL ou Redis ne répond pas."
        ),
        tags=["Système"],
        responses={200: HealthSerializer, 503: ErrorSerializer},
    )
    def get(self, request: Request) -> Response:
        failures: dict[str, list[str]] = {}
        if not selectors.database_is_up():
            failures["database"] = ["Base de données injoignable."]
        if not selectors.redis_is_up():
            failures["redis"] = ["Redis injoignable."]
        if failures:
            raise ServiceUnavailable("Service temporairement indisponible.", failures)
        return Response({"status": "ok", "database": "ok", "redis": "ok"})


def _is_api(request: HttpRequest) -> bool:
    return request.path.startswith("/api/")


def not_found(request: HttpRequest, exception: Exception) -> HttpResponse:
    """404 for URLs no view matches: JSON under /api/, Django's page elsewhere."""
    if _is_api(request):
        return JsonResponse(error_payload("not_found", NOT_FOUND_MESSAGE), status=404)
    return defaults.page_not_found(request, exception)


def server_error(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
    """500 outside DRF views: JSON under /api/, Django's page elsewhere."""
    if _is_api(request):
        return JsonResponse(error_payload("server_error", SERVER_ERROR_MESSAGE), status=500)
    return defaults.server_error(request)
