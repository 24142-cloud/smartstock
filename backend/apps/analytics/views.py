"""Analytics endpoints: ``analytics/runs/``, ``analytics/forecasts/``,
``analytics/recommendations/`` and ``analytics/classifications/`` (``endpoints.md``
§ 11.1, 11.2, 11.3 and 11.5).

Both roles read every result; only an administrateur triggers a run (``IsAdminOrReadOnly``).
A trigger answers **202** at once with the queued run; the client polls
``analytics/runs/{id}/`` while it is ``QUEUED`` or ``RUNNING``.
"""

from __future__ import annotations

from typing import Any

from django.db.models import F, QuerySet
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
    extend_schema_view,
)
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from apps.analytics import selectors
from apps.analytics.filters import (
    AnomalyFilter,
    ClassificationFilter,
    ForecastFilter,
    ForecastOverviewFilter,
    RecommendationFilter,
    RunFilter,
)
from apps.analytics.models import (
    AnalyticsRun,
    Anomaly,
    Forecast,
    ProductClassification,
    Recommendation,
    RecommendationStatus,
)
from apps.analytics.serializers import (
    AnalyticsRunSerializer,
    AnomalyDetailSerializer,
    AnomalySerializer,
    ClassificationMatrixSerializer,
    ClassificationSerializer,
    CreatedOrdersSerializer,
    CreateOrdersSerializer,
    DismissSerializer,
    ForecastOverviewItemSerializer,
    ForecastSerializer,
    ForecastSummarySerializer,
    ParetoSerializer,
    ProductForecastSerializer,
    RecommendationSerializer,
    RecommendationSummarySerializer,
    ReviewSerializer,
    RunCreateSerializer,
)
from apps.analytics.services import detection, recommendations, runs
from apps.core.permissions import IsAdminOrReadOnly, IsAuthenticatedStaff
from apps.core.serializers import ErrorSerializer
from apps.inventory.selectors import purchase_order_list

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
        description="Un module (`ABC_XYZ`, `FORECAST`, `REPLENISHMENT`) ou toute la chaîne "
        "(`ALL`). Réponse immédiate (202) avec l'exécution en attente ; le calcul se fait en "
        "arrière-plan. "
        "`parameters` peut surcharger `classification_months` (3 à 36), `horizon_weeks` "
        "(1 à 12) et `simulation_months` (1 à 18).",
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


FORECAST_RUN_PARAMETER = OpenApiParameter(
    "run",
    OpenApiTypes.INT,
    description="Exécution de prévision (défaut : la dernière réussie).",
)
OVERVIEW_ORDERING = {"wape": "wape", "expected_qty": "expected_qty", "name": "product__name"}


class ForecastQuerySerializer(serializers.Serializer):
    run = serializers.IntegerField(min_value=1, required=False)


class ProductForecastQuerySerializer(serializers.Serializer):
    history_weeks = serializers.IntegerField(
        min_value=4,
        max_value=selectors.HISTORY_WEEKS_MAX,
        default=selectors.HISTORY_WEEKS_DEFAULT,
    )


@extend_schema_view(
    list=extend_schema(
        summary="Prévisions par semaine",
        description="Une ligne par produit et par semaine prévue, de la dernière exécution "
        "réussie (ou de `run`). `date_from` / `date_to` portent sur `period_start`.",
        tags=["Prévisions"],
        parameters=[FORECAST_RUN_PARAMETER],
    ),
)
class ForecastViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsAuthenticatedStaff]
    serializer_class = ForecastSerializer
    filterset_class = ForecastFilter
    search_fields = ["product__name", "product__reference"]
    ordering_fields = ["period_start", "product"]

    def _run(self) -> AnalyticsRun | None:
        serializer = ForecastQuerySerializer(data=self.request.query_params)
        serializer.is_valid(raise_exception=True)
        run_id = serializer.validated_data.get("run")  # pyright: ignore[reportOptionalMemberAccess]
        run = selectors.forecast_run(run_id)
        if run_id is not None and run is None:
            raise ValidationError({"run": ["Aucune prévision réussie pour cette exécution."]})
        return run

    def get_queryset(self) -> QuerySet[Forecast]:  # pyright: ignore[reportIncompatibleMethodOverride]
        queryset = selectors.forecast_list()
        if getattr(self, "swagger_fake_view", False):
            return queryset
        run = self._run()
        return queryset.filter(run=run) if run else queryset.none()

    @extend_schema(
        summary="Vue d'ensemble des prévisions",
        description="Une ligne par produit : modèle retenu, précision en test (WAPE), "
        "demande attendue sur l'horizon avec son intervalle, précision réalisée des "
        "prévisions passées (12 dernières semaines), tendance, classe et profil. "
        "Recherche : nom ou référence ; `ordering` : `wape`, `expected_qty`, `name`.",
        tags=["Prévisions"],
        parameters=[FORECAST_RUN_PARAMETER],
        responses={200: ForecastOverviewItemSerializer(many=True), 400: E400, 401: E401},
    )
    @action(
        detail=False,
        methods=["get"],
        filterset_class=ForecastOverviewFilter,
        ordering_fields=[],
    )
    def overview(self, request: Request) -> Response:
        queryset = self.filter_queryset(selectors.forecast_overview(self._run()))
        ordering = request.query_params.get("ordering", "")
        field = OVERVIEW_ORDERING.get(ordering.lstrip("-"))
        if field:
            column = F(field)
            expression = (
                column.desc(nulls_last=True)
                if ordering.startswith("-")
                else column.asc(nulls_last=True)
            )
            queryset = queryset.order_by(expression, "product__name")
        page = self.paginate_queryset(queryset)
        items = list(page if page is not None else queryset)
        context = {"realized": selectors.realized_by_product([item.product_id for item in items])}  # pyright: ignore[reportAttributeAccessIssue]
        data = ForecastOverviewItemSerializer(items, many=True, context=context).data
        if page is not None:
            return self.get_paginated_response(data)
        return Response(data)

    @extend_schema(
        summary="Résumé des prévisions",
        description="Précision du modèle retenu contre la référence naïve, produits en "
        "confiance faible, modèles retenus le plus souvent, précision réalisée (toujours à "
        "jour) et phrases d'explication. `run_id` est `null` avant la première prévision.",
        tags=["Prévisions"],
        parameters=[FORECAST_RUN_PARAMETER],
        responses={200: ForecastSummarySerializer, 400: E400, 401: E401},
    )
    @action(detail=False, methods=["get"], pagination_class=None, filterset_class=None)
    def summary(self, request: Request) -> Response:
        return Response(ForecastSummarySerializer(selectors.forecast_summary(self._run())).data)

    @extend_schema(
        summary="Prévision d'un produit",
        description="Historique hebdomadaire (`history_weeks`, 52 par défaut, 104 au plus), "
        "prévision avec intervalle à 80 %, prévisions passées avec la demande réelle, modèle "
        "retenu et sa raison, métriques, comparaison des candidats, tendance et saisonnalité.",
        tags=["Prévisions"],
        parameters=[
            OpenApiParameter(
                "history_weeks", OpenApiTypes.INT, description="Semaines d'historique (4 à 104)."
            )
        ],
        responses={200: ProductForecastSerializer, 400: E400, 401: E401, 404: E404},
    )
    @action(
        detail=False,
        methods=["get"],
        url_path=r"by-product/(?P<product_id>\d+)",
        pagination_class=None,
        filterset_class=None,
    )
    def by_product(self, request: Request, product_id: str) -> Response:
        query = ProductForecastQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        result = selectors.product_forecast(
            int(product_id),
            query.validated_data["history_weeks"],  # pyright: ignore[reportOptionalSubscript]
        )
        if result is None:
            raise NotFound("Aucune prévision pour ce produit.")
        return Response(ProductForecastSerializer(result).data)


# ─── Recommendations ──────────────────────────────────────────────────

RECOMMENDATION_ORDERING = {
    "priority": ("priority_rank", "abc_rank"),
    "suggested_date": ("suggested_date",),
    "estimated_cost": ("estimated_cost",),
    "days_of_cover": ("days_of_cover",),
}
RECOMMENDATION_RUN_PARAMETER = OpenApiParameter(
    "run",
    OpenApiTypes.INT,
    description="Exécution de réapprovisionnement (défaut : la dernière réussie).",
)
E409_STALE = OpenApiResponse(
    ErrorSerializer,
    description="Une recommandation n'est plus à traiter (déjà commandée ou ignorée, ou "
    "remplacée par une exécution plus récente), ou un produit / fournisseur est archivé : "
    "aucune commande n'est créée.",
)


@extend_schema_view(
    list=extend_schema(
        summary="Recommandations de réapprovisionnement",
        description="De la dernière exécution réussie (ou de `run`), à traiter (`OPEN`) par "
        "défaut ; triées par priorité, puis couverture la plus courte, puis classe ABC. "
        "`ordering` : `priority`, `suggested_date`, `estimated_cost`, `days_of_cover` "
        "(préfixe `-` : décroissant).",
        tags=["Réapprovisionnement"],
        parameters=[RECOMMENDATION_RUN_PARAMETER],
    ),
    retrieve=extend_schema(
        summary="Détail d'une recommandation",
        tags=["Réapprovisionnement"],
        responses={200: RecommendationSerializer, 401: E401, 404: E404},
    ),
)
class RecommendationViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    """Both roles read the recommendations and act on them (create the orders, dismiss)."""

    permission_classes = [IsAuthenticatedStaff]
    serializer_class = RecommendationSerializer
    filterset_class = RecommendationFilter
    search_fields = ["product__name", "product__reference"]
    ordering_fields: list[str] = []

    def _run(self) -> AnalyticsRun | None:
        serializer = ForecastQuerySerializer(data=self.request.query_params)
        serializer.is_valid(raise_exception=True)
        run_id = serializer.validated_data.get("run")  # pyright: ignore[reportOptionalMemberAccess]
        run = selectors.recommendation_run(run_id)
        if run_id is not None and run is None:
            raise ValidationError(
                {"run": ["Aucun réapprovisionnement réussi pour cette exécution."]}
            )
        return run

    def get_queryset(self) -> QuerySet[Recommendation]:  # pyright: ignore[reportIncompatibleMethodOverride]
        queryset = selectors.recommendation_list()
        if getattr(self, "swagger_fake_view", False) or self.action != "list":
            return queryset
        run = self._run()
        if run is None:
            return queryset.none()
        queryset = queryset.filter(run=run)
        if "status" not in self.request.query_params:
            queryset = queryset.filter(status=RecommendationStatus.OPEN)
        ordering = self.request.query_params.get("ordering", "")
        fields = RECOMMENDATION_ORDERING.get(ordering.lstrip("-"))
        if fields:
            descending = ordering.startswith("-")
            queryset = queryset.order_by(
                *(
                    F(name).desc(nulls_last=True) if descending else F(name).asc(nulls_last=True)
                    for name in fields
                ),
                "pk",
            )
        return queryset

    @extend_schema(
        summary="Résumé du réapprovisionnement",
        description="Commandes à passer aujourd'hui et leur coût estimé, recommandations à "
        "traiter par priorité, budget d'achat (`null` sans budget) et simulation de la "
        "politique sur les derniers mois (recommandée contre seuil actuel). `run_id` est "
        "`null` avant la première exécution.",
        tags=["Réapprovisionnement"],
        parameters=[RECOMMENDATION_RUN_PARAMETER],
        responses={200: RecommendationSummarySerializer, 400: E400, 401: E401},
    )
    @action(detail=False, methods=["get"], pagination_class=None, filterset_class=None)
    def summary(self, request: Request) -> Response:
        data = selectors.recommendation_summary(self._run())
        return Response(RecommendationSummarySerializer(data).data)

    @extend_schema(
        summary="Créer les commandes",
        description="Une commande `PENDING` par fournisseur principal, une ligne par "
        "recommandation (quantité suggérée et prix du produit par défaut) ; chaque "
        "recommandation passe à `ORDERED`. Tout ou rien.",
        tags=["Réapprovisionnement"],
        request=CreateOrdersSerializer,
        responses={201: CreatedOrdersSerializer, 400: E400, 401: E401, 409: E409_STALE},
    )
    @action(
        detail=False,
        methods=["post"],
        url_path="create-orders",
        pagination_class=None,
        filterset_class=None,
    )
    def create_orders(self, request: Request) -> Response:
        serializer = CreateOrdersSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data: dict[str, Any] = serializer.validated_data  # pyright: ignore[reportAssignmentType]
        orders = recommendations.create_orders(
            items=[
                recommendations.OrderItem(
                    recommendation_id=item["recommendation"],
                    quantity=item.get("quantity"),
                    unit_cost=item.get("unit_cost"),
                )
                for item in data["items"]
            ],
            user=request.user,
            expected_at=data.get("expected_at"),
            notes=data.get("notes", ""),
            request=request,
        )
        detailed = list(
            purchase_order_list().filter(pk__in=[order.pk for order in orders]).order_by("pk")
        )
        return Response(
            CreatedOrdersSerializer({"orders": detailed}).data, status=status.HTTP_201_CREATED
        )

    @extend_schema(
        summary="Ignorer une recommandation",
        description="Le motif est obligatoire et reste dans l'historique et le journal.",
        tags=["Réapprovisionnement"],
        request=DismissSerializer,
        responses={
            200: RecommendationSerializer,
            400: E400,
            401: E401,
            404: E404,
            409: OpenApiResponse(ErrorSerializer, description="Recommandation déjà traitée."),
        },
    )
    @action(detail=True, methods=["post"], pagination_class=None, filterset_class=None)
    def dismiss(self, request: Request, pk: str | None = None) -> Response:
        recommendation = self.get_object()
        serializer = DismissSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        recommendations.dismiss(
            recommendation_id=recommendation.pk,
            reason=serializer.validated_data["reason"].strip(),  # pyright: ignore[reportOptionalSubscript]
            user=request.user,
            request=request,
        )
        return Response(
            RecommendationSerializer(selectors.recommendation_list().get(pk=recommendation.pk)).data
        )


@extend_schema_view(
    list=extend_schema(
        summary="Anomalies détectées",
        description="Toutes exécutions confondues, les plus récentes d'abord. `ordering` : "
        "`occurred_at` (défaut `-occurred_at`), `score`. `date_from` / `date_to` portent sur "
        "`occurred_at`.",
        tags=["Anomalies"],
    ),
    retrieve=extend_schema(
        summary="Détail d'une anomalie",
        description="L'anomalie et ses mouvements concernés (rafale, journée, ajustements).",
        tags=["Anomalies"],
        responses={200: AnomalyDetailSerializer, 401: E401, 404: E404},
    ),
)
class AnomalyViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Both roles read the anomalies and review them."""

    permission_classes = [IsAuthenticatedStaff]
    filterset_class = AnomalyFilter
    search_fields = ["product__name", "product__reference"]
    ordering_fields = ["occurred_at", "score"]
    ordering = ["-occurred_at", "-pk"]

    def get_queryset(self) -> QuerySet[Anomaly]:  # pyright: ignore[reportIncompatibleMethodOverride]
        if self.action == "list":
            return selectors.anomaly_list()
        return selectors.anomaly_detail()

    def get_serializer_class(self) -> type[serializers.BaseSerializer]:  # pyright: ignore[reportIncompatibleMethodOverride]
        return AnomalySerializer if self.action == "list" else AnomalyDetailSerializer

    @extend_schema(
        summary="Vérifier une anomalie",
        description="Statut `CONFIRMED`, `JUSTIFIED` ou `FALSE_POSITIVE` ; le commentaire est "
        "obligatoire pour `JUSTIFIED` et `FALSE_POSITIVE`. Une anomalie déjà vérifiée peut "
        "être revue (un gestionnaire ne change pas la vérification d'un administrateur, et ne "
        "justifie ni n'écarte une anomalie sur ses propres mouvements) ; chaque vérification "
        "est journalisée (ANOMALY_REVIEW). Une anomalie "
        "justifiée ou fausse alerte sort ses mouvements de l'entraînement suivant et n'est "
        "plus signalée pour la même raison.",
        tags=["Anomalies"],
        request=ReviewSerializer,
        responses={
            200: AnomalyDetailSerializer,
            400: E400,
            401: E401,
            403: OpenApiResponse(
                ErrorSerializer,
                description="Un gestionnaire ne peut pas justifier ni écarter une anomalie sur "
                "ses propres mouvements, ni changer la vérification d'un administrateur.",
            ),
            404: E404,
        },
    )
    @action(detail=True, methods=["post"], pagination_class=None, filterset_class=None)
    def review(self, request: Request, pk: str | None = None) -> Response:
        anomaly = self.get_object()
        serializer = ReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data: dict[str, Any] = serializer.validated_data  # pyright: ignore[reportAssignmentType]
        detection.review(
            anomaly_id=anomaly.pk,
            status=data["status"],
            comment=data["comment"],
            user=request.user,
            request=request,
        )
        return Response(AnomalyDetailSerializer(selectors.anomaly_detail().get(pk=anomaly.pk)).data)
