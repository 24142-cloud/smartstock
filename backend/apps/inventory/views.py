"""Inventory endpoints: ``movements/``, ``alerts/``, ``notifications/summary/``
(``endpoints.md`` § 7, 9 and 13).

Both roles record movements and read alerts (``IsAuthenticatedStaff``). Movements are
immutable: the viewset has no update or delete route, so ``PUT`` / ``PATCH`` / ``DELETE``
answer 405.
"""

from __future__ import annotations

from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsAuthenticatedStaff
from apps.core.serializers import ErrorSerializer
from apps.inventory import selectors, services
from apps.inventory.filters import AlertFilter, MovementFilter
from apps.inventory.serializers import (
    AlertSerializer,
    MovementCreateSerializer,
    MovementSerializer,
    NotificationSummarySerializer,
    UserRefSerializer,
)

E400 = OpenApiResponse(ErrorSerializer, description="Données invalides.")
E401 = OpenApiResponse(ErrorSerializer, description="Non authentifié.")
E404 = OpenApiResponse(ErrorSerializer, description="Introuvable.")

MOVEMENT_SEARCH = ["product__name", "product__reference", "comment"]
MOVEMENT_ORDERING = ["occurred_at", "quantity"]


@extend_schema_view(
    list=extend_schema(
        summary="Lister les mouvements de stock",
        description="Du plus récent au plus ancien par défaut. Recherche : nom ou référence du "
        "produit, commentaire. `date_from` / `date_to` portent sur `occurred_at`.",
        tags=["Mouvements"],
    ),
    retrieve=extend_schema(
        summary="Détail d'un mouvement",
        tags=["Mouvements"],
        responses={200: MovementSerializer, 401: E401, 404: E404},
    ),
    create=extend_schema(
        summary="Enregistrer un mouvement de stock",
        description="Entrée (`IN`, fournisseur par défaut celui du produit), sortie (`OUT`, "
        "motif obligatoire) ou ajustement (`ADJUSTMENT`, quantité signée, commentaire "
        "obligatoire). Met à jour le stock, les alertes et le journal d'audit en une "
        "transaction.",
        tags=["Mouvements"],
        request=MovementCreateSerializer,
        responses={
            201: MovementSerializer,
            400: E400,
            401: E401,
            409: OpenApiResponse(
                ErrorSerializer,
                description="Stock insuffisant (le message donne la quantité disponible) ou "
                "produit archivé.",
            ),
        },
    ),
)
class MovementViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [IsAuthenticatedStaff]
    serializer_class = MovementSerializer
    filterset_class = MovementFilter
    search_fields = MOVEMENT_SEARCH
    ordering_fields = MOVEMENT_ORDERING
    ordering = ["-occurred_at", "-id"]

    def get_queryset(self):  # pyright: ignore[reportIncompatibleMethodOverride]
        return selectors.movement_list()

    @extend_schema(
        summary="Auteurs des mouvements",
        description="Utilisateurs ayant saisi au moins un mouvement, par nom : options du "
        "filtre « Saisi par » (lisible par les deux rôles, contrairement à `users/`).",
        tags=["Mouvements"],
        responses={200: UserRefSerializer(many=True), 401: E401},
    )
    @action(detail=False, methods=["get"], pagination_class=None)
    def authors(self, request: Request) -> Response:
        return Response(UserRefSerializer(selectors.movement_authors(), many=True).data)

    def create(self, request: Request) -> Response:
        serializer = MovementCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        supplier = data.get("supplier")  # pyright: ignore[reportAttributeAccessIssue]
        movement = services.record_movement(
            product_id=data["product"].pk,  # pyright: ignore[reportIndexIssue]
            movement_type=data["movement_type"],  # pyright: ignore[reportIndexIssue]
            quantity=data["quantity"],  # pyright: ignore[reportIndexIssue]
            user=request.user,
            occurred_at=data.get("occurred_at"),  # pyright: ignore[reportAttributeAccessIssue]
            reason=data.get("reason"),  # pyright: ignore[reportAttributeAccessIssue]
            supplier_id=supplier.pk if supplier else None,
            comment=data.get("comment", ""),  # pyright: ignore[reportAttributeAccessIssue]
            request=request,
        )
        fresh = self.get_queryset().get(pk=movement.pk)
        return Response(MovementSerializer(fresh).data, status=status.HTTP_201_CREATED)


@extend_schema_view(
    list=extend_schema(
        summary="Lister les alertes",
        description="Les plus récentes d'abord. `status=open` : en cours ; `status=resolved` : "
        "historique. `date_from` / `date_to` portent sur `created_at`.",
        tags=["Alertes"],
    ),
    retrieve=extend_schema(
        summary="Détail d'une alerte",
        tags=["Alertes"],
        responses={200: AlertSerializer, 401: E401, 404: E404},
    ),
)
class AlertViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticatedStaff]
    serializer_class = AlertSerializer
    filterset_class = AlertFilter
    search_fields = ["product__name", "product__reference"]
    ordering_fields = ["created_at"]
    ordering = ["-created_at", "-id"]

    def get_queryset(self):  # pyright: ignore[reportIncompatibleMethodOverride]
        return selectors.alert_list()

    @extend_schema(
        summary="Clôturer une alerte",
        description="Pour les alertes `CLASS_CHANGE` uniquement : une alerte de stock se résout "
        "d'elle-même quand le stock remonte.",
        tags=["Alertes"],
        request=None,
        responses={
            200: AlertSerializer,
            401: E401,
            404: E404,
            409: OpenApiResponse(
                ErrorSerializer, description="Alerte de stock, ou alerte déjà résolue."
            ),
        },
    )
    @action(detail=True, methods=["post"])
    def resolve(self, request: Request, pk: str | None = None) -> Response:
        alert = self.get_object()
        services.resolve_alert(alert_id=alert.pk, user=request.user, request=request)
        return Response(AlertSerializer(self.get_queryset().get(pk=alert.pk)).data)


class NotificationSummaryView(APIView):
    permission_classes = [IsAuthenticatedStaff]

    @extend_schema(
        summary="Résumé des notifications",
        description="Pour la cloche de l'en-tête (interrogée toutes les 60 s) : nombre "
        "d'alertes ouvertes et les 20 plus récentes.",
        tags=["Système"],
        responses={200: NotificationSummarySerializer, 401: E401},
    )
    def get(self, request: Request) -> Response:
        return Response(NotificationSummarySerializer(selectors.notification_summary()).data)
