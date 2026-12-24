"""API views (thin: serializer → selector) of the dashboard app."""

from __future__ import annotations

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import IsAuthenticatedStaff
from apps.core.serializers import ErrorSerializer
from apps.dashboard import selectors
from apps.dashboard.serializers import (
    DashboardSummarySerializer,
    MovementsChartQuerySerializer,
    MovementsChartSerializer,
    TopProductSerializer,
    TopProductsQuerySerializer,
)

E401 = OpenApiResponse(ErrorSerializer, description="Non authentifié.")


class DashboardSummaryView(APIView):
    permission_classes = [IsAuthenticatedStaff]

    @extend_schema(
        summary="Résumé du tableau de bord",
        description="Indicateurs avec les chiffres de leur ligne secondaire, liste « À traiter » "
        "(alertes ouvertes, ruptures d'abord ; commandes attendues aujourd'hui ou en retard) "
        "et les 10 dernières opérations. Recommandations, anomalies et prévisions s'y "
        "ajoutent avec les analyses (Phase 7).",
        tags=["Tableau de bord"],
        responses={200: DashboardSummarySerializer, 401: E401},
    )
    def get(self, request: Request) -> Response:
        return Response(DashboardSummarySerializer(selectors.summary()).data)


class MovementsChartView(APIView):
    permission_classes = [IsAuthenticatedStaff]

    @extend_schema(
        summary="Graphique des mouvements",
        description="Entrées et sorties (unités et valeur au prix actuel) par jour (7d, 30d), "
        "par semaine (90d) ou par mois (12m), période en cours comprise, avec les totaux de "
        "la période et de la précédente. Les ajustements n'y figurent pas.",
        tags=["Tableau de bord"],
        parameters=[MovementsChartQuerySerializer],
        responses={
            200: MovementsChartSerializer,
            400: OpenApiResponse(ErrorSerializer, description="Période inconnue."),
            401: E401,
        },
    )
    def get(self, request: Request) -> Response:
        query = MovementsChartQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        chart = selectors.movements_chart(query.validated_data["period"])
        return Response(MovementsChartSerializer(chart).data)


class TopProductsView(APIView):
    permission_classes = [IsAuthenticatedStaff]

    @extend_schema(
        summary="Produits les plus ou les moins demandés",
        description="Demande (sorties Vente et Usage interne) des produits actifs sur les "
        "`days` derniers jours, aujourd'hui compris, avec sa courbe. `order=least` garde les "
        "produits sans aucune demande : le stock dormant.",
        tags=["Tableau de bord"],
        parameters=[TopProductsQuerySerializer],
        responses={
            200: TopProductSerializer(many=True),
            400: OpenApiResponse(ErrorSerializer, description="Paramètre invalide."),
            401: E401,
        },
    )
    def get(self, request: Request) -> Response:
        query = TopProductsQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        rows = selectors.top_products(**query.validated_data)
        return Response(TopProductSerializer(rows, many=True).data)
