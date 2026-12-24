"""Analytics endpoints: ``analytics/runs/`` and ``analytics/classifications/``
(``endpoints.md`` § 11.1 and 11.5).

Both roles read every result; only an administrateur triggers a run (``IsAdminOrReadOnly``).
A trigger answers **202** at once with the queued run; the client polls
``analytics/runs/{id}/`` while it is ``QUEUED`` or ``RUNNING``.
"""

from __future__ import annotations

from typing import Any

from django.db.models import QuerySet
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from apps.analytics import selectors
from apps.analytics.filters import ClassificationFilter, RunFilter
from apps.analytics.models import AnalyticsRun, ProductClassification
from apps.analytics.serializers import (
    AnalyticsRunSerializer,
    ClassificationMatrixSerializer,
    ClassificationSerializer,
    ParetoSerializer,
    RunCreateSerializer,
)
from apps.analytics.services import runs
from apps.core.permissions import IsAdminOrReadOnly, IsAuthenticatedStaff
from apps.core.serializers import ErrorSerializer

E400 = OpenApiResponse(ErrorSerializer, description="Données invalides.")
E401 = OpenApiResponse(ErrorSerializer, description="Non authentifié.")
E403 = OpenApiResponse(ErrorSerializer, description="Réservé aux administrateurs.")
E404 = OpenApiResponse(ErrorSerializer, description="Introuvable.")

RUN_PARAMETER = OpenApiParameter(
    "run",
    OpenApiTypes.INT,
    description="Exécution ABC/XYZ (défaut : la dernière réussie).",
)


@extend_schema_view(
    list=extend_schema(
        summary="Historique des analyses",
        description="Exécutions de premier niveau (une chaîne `ALL` porte ses étapes dans "
        "`steps`), les plus récentes d'abord. `scheduled=true` : lancées par la planification "
        "nocturne ou la ligne de commande.",
        tags=["Analyses"],
    ),
    retrieve=extend_schema(
        summary="Détail et statut d'une analyse",
        description="À interroger toutes les 2 s tant que le statut est `QUEUED` ou `RUNNING`.",
        tags=["Analyses"],
        responses={200: AnalyticsRunSerializer, 401: E401, 404: E404},
    ),
    create=extend_schema(
        summary="Lancer une analyse",
        description="Un module (`ABC_XYZ`) ou toute la chaîne (`ALL`). Réponse immédiate "
        "(202) avec l'exécution en attente ; le calcul se fait en arrière-plan. "
        "`parameters` peut surcharger `classification_months` (3 à 36).",
        tags=["Analyses"],
        request=RunCreateSerializer,
        responses={
            202: AnalyticsRunSerializer,
            400: E400,
            401: E401,
            403: E403,
            409: OpenApiResponse(
                ErrorSerializer,
                description="Une exécution du même module, ou une chaîne `ALL`, est déjà en "
                "attente ou en cours (le message donne son numéro).",
            ),
        },
    ),
)
class AnalyticsRunViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [IsAdminOrReadOnly]
    serializer_class = AnalyticsRunSerializer
    filterset_class = RunFilter
    ordering_fields = ["created_at"]
    ordering = ["-created_at", "-id"]

    def get_queryset(self):  # pyright: ignore[reportIncompatibleMethodOverride]
        return selectors.run_list()

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = RunCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data: dict[str, Any] = serializer.validated_data  # pyright: ignore[reportAssignmentType]
        run = runs.trigger_run(
            module=data["module"],
            user=request.user,
            parameters=data.get("parameters") or {},
            request=request,
        )
        fresh = self.get_queryset().get(pk=run.pk)
        return Response(AnalyticsRunSerializer(fresh).data, status=status.HTTP_202_ACCEPTED)


class ClassificationQuerySerializer(serializers.Serializer):
    run = serializers.IntegerField(min_value=1, required=False)
    all_runs = serializers.BooleanField(required=False, default=False)


@extend_schema_view(
    list=extend_schema(
        summary="Classification ABC/XYZ des produits",
        description="Résultats de la dernière exécution réussie (ou de `run`), par valeur "
        "consommée décroissante. `all_runs=true` avec `product` : historique des classes du "
        "produit, de la plus récente à la plus ancienne. Recherche : nom ou référence.",
        tags=["Classification"],
        parameters=[
            RUN_PARAMETER,
            OpenApiParameter(
                "all_runs",
                OpenApiTypes.BOOL,
                description="`true` avec `product` : toutes les exécutions (historique).",
            ),
        ],
    ),
)
class ClassificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticatedStaff]
    serializer_class = ClassificationSerializer
    filterset_class = ClassificationFilter
    search_fields = ["product__name", "product__reference"]
    # ``?ordering=consumption_value|cv|name`` (``-`` for descending) is applied in
    # ``filter_queryset``: ``name`` is the product's name.
    ordering_fields: list[str] = []

    def _query(self) -> dict[str, Any]:
        serializer = ClassificationQuerySerializer(data=self.request.query_params)
        serializer.is_valid(raise_exception=True)
        return serializer.validated_data  # pyright: ignore[reportReturnType]

    def get_queryset(self) -> QuerySet[ProductClassification]:  # pyright: ignore[reportIncompatibleMethodOverride]
        queryset = selectors.classification_list()
        if getattr(self, "swagger_fake_view", False):
            return queryset
        query = self._query()
        if query["all_runs"]:
            if "product" not in self.request.query_params:
                raise ValidationError({"all_runs": ["`all_runs` s'utilise avec `product`."]})
            return queryset.filter(run__status="SUCCESS").order_by("-run__finished_at", "-pk")
        run = selectors.classification_run(query.get("run"))
        return queryset.filter(run=run) if run else queryset.none()

    def filter_queryset(self, queryset: QuerySet[Any]) -> QuerySet[Any]:
        queryset = super().filter_queryset(queryset)
        ordering = self.request.query_params.get("ordering", "")
        name = ordering.lstrip("-")
        if name in ("consumption_value", "cv", "name"):
            field = "product__name" if name == "name" else name
            sign = "-" if ordering.startswith("-") else ""
            queryset = queryset.order_by(f"{sign}{field}", "product__name")
        return queryset

    def _run(self) -> AnalyticsRun | None:
        run_id = self._query().get("run")
        run = selectors.classification_run(run_id)
        if run_id is not None and run is None:
            raise ValidationError({"run": ["Aucune classification réussie pour cette exécution."]})
        return run

    @extend_schema(
        summary="Matrice ABC/XYZ",
        description="Les 9 cellules (toujours présentes) : nombre de produits, part de la "
        "valeur consommée et conseil de gestion ; `needs_attention` pour AY, AZ et BZ. "
        "`run_id` est `null` tant qu'aucune classification n'a réussi.",
        tags=["Classification"],
        parameters=[RUN_PARAMETER],
        responses={200: ClassificationMatrixSerializer, 400: E400, 401: E401},
    )
    @action(detail=False, methods=["get"], pagination_class=None, filterset_class=None)
    def matrix(self, request: Request) -> Response:
        return Response(ClassificationMatrixSerializer(selectors.matrix(self._run())).data)

    @extend_schema(
        summary="Courbe de Pareto",
        description="Tous les produits par valeur consommée décroissante, avec la part "
        "cumulée et la classe ABC ; seuils A et B de l'exécution.",
        tags=["Classification"],
        parameters=[RUN_PARAMETER],
        responses={200: ParetoSerializer, 400: E400, 401: E401},
    )
    @action(detail=False, methods=["get"], pagination_class=None, filterset_class=None)
    def pareto(self, request: Request) -> Response:
        return Response(ParetoSerializer(selectors.pareto(self._run())).data)
