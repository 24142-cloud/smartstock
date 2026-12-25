"""API views of the reports (``endpoints.md`` § 12): validate the query, build the report,
answer it as JSON (preview), PDF or Excel from the same data."""

from __future__ import annotations

from typing import Any, ClassVar

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.renderers import JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import formatting as fr
from apps.core.permissions import IsAuthenticatedStaff
from apps.core.serializers import ErrorSerializer
from apps.reports import selectors
from apps.reports.data import Report
from apps.reports.renderers import (
    XLSX_MEDIA_TYPE,
    PDFRenderer,
    ReportContentNegotiation,
    XLSXRenderer,
)
from apps.reports.serializers import (
    MovementsReportQuerySerializer,
    ProductPerformanceQuerySerializer,
    ReportSerializer,
    StockStateQuerySerializer,
    report_data,
)

FORMAT_NAMES = {"pdf": "un PDF", "xlsx": "un fichier Excel"}


def _too_many(error: selectors.TooManyRowsError, file_format: str) -> ValidationError:
    advice = (
        "Réduisez la période, filtrez, ou téléchargez le fichier Excel."
        if file_format == "pdf"
        else "Réduisez la période ou filtrez."
    )
    return ValidationError(
        {
            "format": [
                f"Trop de lignes pour {FORMAT_NAMES[file_format]} : {fr.number(error.count)} "
                f"lignes, {fr.number(error.limit)} au plus. {advice}"
            ]
        }
    )


def report_schema(summary: str, description: str, query: type[serializers.Serializer]) -> Any:
    return extend_schema(
        summary=summary,
        description=description,
        tags=["Rapports"],
        parameters=[
            query,
            OpenApiParameter(
                "format",
                str,
                enum=["json", "pdf", "xlsx"],
                description="`json` (défaut, aperçu), `pdf` ou `xlsx` (fichier en pièce jointe).",
            ),
        ],
        responses={
            (200, "application/json"): ReportSerializer,
            (200, "application/pdf"): OpenApiTypes.BINARY,
            (200, XLSX_MEDIA_TYPE): OpenApiTypes.BINARY,
            (400, "application/json"): OpenApiResponse(
                ErrorSerializer,
                description="Filtre, période ou format invalide ; fichier trop long.",
            ),
            (401, "application/json"): OpenApiResponse(
                ErrorSerializer, description="Non authentifié."
            ),
        },
    )


class ReportView(APIView):
    """Shared flow: one builder, three formats; errors are always JSON."""

    permission_classes = [IsAuthenticatedStaff]
    renderer_classes = [JSONRenderer, PDFRenderer, XLSXRenderer]
    content_negotiation_class = ReportContentNegotiation
    query_serializer: ClassVar[type[serializers.Serializer]]

    def build(self, params: dict[str, Any], file_format: str) -> Report:
        raise NotImplementedError

    def get(self, request: Request) -> Response:
        file_format = request.accepted_renderer.format  # pyright: ignore[reportOptionalMemberAccess]
        query = self.query_serializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        try:
            report = self.build(dict(query.validated_data), file_format)  # pyright: ignore[reportArgumentType]
        except selectors.TooManyRowsError as error:
            raise _too_many(error, file_format) from error
        if file_format == "json":
            return Response(report_data(report, selectors.PREVIEW_ROWS))
        filename = report.filename(file_format)
        return Response(
            report, headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )

    def finalize_response(self, request: Request, response: Any, *args: Any, **kwargs: Any) -> Any:
        renderer = getattr(request, "accepted_renderer", None)
        if response.status_code >= 400 and renderer is not None and renderer.format != "json":
            request.accepted_renderer = JSONRenderer()
            request.accepted_media_type = JSONRenderer.media_type
        return super().finalize_response(request, response, *args, **kwargs)


class StockStateReportView(ReportView):
    query_serializer = StockStateQuerySerializer

    @report_schema(
        "Rapport : état du stock",
        "Chaque produit actif : quantité, seuil, prix, valeur et état, à l'instant de la "
        "génération ; totaux et répartition par catégorie.",
        StockStateQuerySerializer,
    )
    def get(self, request: Request) -> Response:
        return super().get(request)

    def build(self, params: dict[str, Any], file_format: str) -> Report:
        return selectors.stock_state(
            categories=params.get("category"),
            suppliers=params.get("supplier"),
            statuses=params.get("stock_status"),
            max_rows=selectors.MAX_ROWS.get(file_format),
        )


class ProductPerformanceReportView(ReportView):
    query_serializer = ProductPerformanceQuerySerializer

    @report_schema(
        "Rapport : performance des produits",
        "Par produit actif sur la période (défaut : 90 derniers jours, au plus 3 ans) : "
        "demande (unités, valeur), stock moyen, rotation, couverture, jours de rupture et "
        "classes ABC/XYZ de la dernière classification (filtre `abc_class`) et précision des "
        "prévisions (1 − WAPE) des semaines écoulées de la période.",
        ProductPerformanceQuerySerializer,
    )
    def get(self, request: Request) -> Response:
        return super().get(request)

    def build(self, params: dict[str, Any], file_format: str) -> Report:
        return selectors.product_performance(
            date_from=params["date_from"],
            date_to=params["date_to"],
            categories=params.get("category"),
            suppliers=params.get("supplier"),
            abc_classes=params.get("abc_class"),
            max_rows=selectors.MAX_ROWS.get(file_format),
        )


class MovementsReportView(ReportView):
    query_serializer = MovementsReportQuerySerializer

    @report_schema(
        "Rapport : historique des mouvements",
        "Mouvements de la période (au plus 3 ans), par date ; totaux par type et par motif. "
        "L'aperçu JSON montre les 200 premières lignes ; un PDF en contient au plus 5 000, "
        "un fichier Excel 100 000.",
        MovementsReportQuerySerializer,
    )
    def get(self, request: Request) -> Response:
        return super().get(request)

    def build(self, params: dict[str, Any], file_format: str) -> Report:
        return selectors.movements(
            date_from=params["date_from"],
            date_to=params["date_to"],
            types=params.get("movement_type"),
            reasons=params.get("reason"),
            products=params.get("product"),
            categories=params.get("category"),
            authors=params.get("created_by"),
            limit=selectors.PREVIEW_ROWS if file_format == "json" else None,
            max_rows=selectors.MAX_ROWS.get(file_format),
        )
