"""Health check and JSON 404 / 500 handlers for the API."""

from typing import Any

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views import defaults
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import mixins, viewsets
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import selectors, services
from apps.core.exceptions import ServiceUnavailable, error_payload
from apps.core.filters import AuditLogFilter
from apps.core.messages import NOT_FOUND_MESSAGE, SERVER_ERROR_MESSAGE
from apps.core.models import AuditLog, SystemSettings
from apps.core.permissions import IsAdmin
from apps.core.serializers import (
    AuditLogDetailSerializer,
    AuditLogSerializer,
    ErrorSerializer,
    HealthSerializer,
    PublicSettingsSerializer,
    SystemSettingsSerializer,
)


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


class SettingsView(APIView):
    """The system settings (administrators)."""

    permission_classes = [IsAdmin]

    @extend_schema(
        operation_id="settings_retrieve",
        summary="Paramètres du système",
        tags=["Système"],
        responses={200: SystemSettingsSerializer, 401: ErrorSerializer, 403: ErrorSerializer},
    )
    def get(self, request: Request) -> Response:
        return Response(SystemSettingsSerializer(SystemSettings.load()).data)

    @extend_schema(
        operation_id="settings_partial_update",
        summary="Modifier les paramètres du système",
        description=(
            "Sous-ensemble des champs. Les règles croisées (seuil A < seuil B, somme des poids "
            "= 1…) sont vérifiées avec les valeurs enregistrées. Journalisé (SETTINGS_CHANGE)."
        ),
        tags=["Système"],
        request=SystemSettingsSerializer,
        responses={
            200: SystemSettingsSerializer,
            400: ErrorSerializer,
            401: ErrorSerializer,
            403: ErrorSerializer,
        },
    )
    def patch(self, request: Request) -> Response:
        serializer = SystemSettingsSerializer(
            SystemSettings.load(), data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        instance = services.update_settings(
            actor=request.user, data=dict(serializer.validated_data), request=request
        )
        return Response(SystemSettingsSerializer(instance).data)


class PublicSettingsView(APIView):
    """What every screen needs: company name, currency, time zone, working days and hours."""

    @extend_schema(
        operation_id="settings_public",
        summary="Paramètres publics",
        description="Nom de l'entreprise, devise, fuseau horaire, jours et heures ouvrés.",
        tags=["Système"],
        responses={200: PublicSettingsSerializer, 401: ErrorSerializer},
    )
    def get(self, request: Request) -> Response:
        current = SystemSettings.load()
        return Response(
            PublicSettingsSerializer(
                {
                    "company_name": current.company_name,
                    "currency": current.currency,
                    "timezone": settings.TIME_ZONE,
                    "forecast_horizon_weeks": current.forecast_horizon_weeks,
                    "working_days": current.working_days,
                    "working_hours_start": current.working_hours_start,
                    "working_hours_end": current.working_hours_end,
                }
            ).data
        )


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


AUDIT_ERRORS = {
    401: OpenApiResponse(ErrorSerializer, description="Non authentifié."),
    403: OpenApiResponse(ErrorSerializer, description="Réservé aux administrateurs."),
}


@extend_schema_view(
    list=extend_schema(
        summary="Journal d'audit",
        description="Toutes les écritures (créations, modifications, mouvements, réceptions, "
        "connexions, paramètres…), les plus récentes d'abord. Filtres : auteur, action, type "
        "et identifiant de l'objet, période ; `search` sur le libellé de l'objet.",
        tags=["Système"],
        responses={200: AuditLogSerializer(many=True), **AUDIT_ERRORS},
    ),
    retrieve=extend_schema(
        summary="Entrée du journal",
        description="Avec `change_rows` : les changements en français (libellé, avant, après), "
        "les identifiants remplacés par les noms.",
        tags=["Système"],
        responses={
            200: AuditLogDetailSerializer,
            404: OpenApiResponse(ErrorSerializer, description="Entrée inconnue."),
            **AUDIT_ERRORS,
        },
    ),
)
class AuditLogViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAdmin]
    queryset = AuditLog.objects.select_related("actor")
    filterset_class = AuditLogFilter
    search_fields = ["target_repr"]
    ordering_fields = ["created_at"]
    ordering = ["-created_at", "-id"]

    def get_serializer_class(self):  # pyright: ignore[reportIncompatibleMethodOverride]
        return AuditLogDetailSerializer if self.action == "retrieve" else AuditLogSerializer
