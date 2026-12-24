"""DRF renderers and content negotiation of the reports: ``?format=json|pdf|xlsx``."""

from __future__ import annotations

from typing import Any

from rest_framework.exceptions import ValidationError
from rest_framework.negotiation import DefaultContentNegotiation
from rest_framework.renderers import BaseRenderer

from apps.reports import excel, pdf
from apps.reports.data import Report

FORMAT_MESSAGE = "Format inconnu : choisissez json, pdf ou xlsx."
XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class PDFRenderer(BaseRenderer):
    media_type = "application/pdf"
    format = "pdf"
    charset = None
    render_style = "binary"

    def render(
        self, data: Any, accepted_media_type: str | None = None, renderer_context: Any = None
    ) -> bytes:
        if not isinstance(data, Report):
            raise TypeError("Le rendu PDF attend un rapport.")
        return pdf.render(data)


class XLSXRenderer(BaseRenderer):
    media_type = XLSX_MEDIA_TYPE
    format = "xlsx"
    charset = None
    render_style = "binary"

    def render(
        self, data: Any, accepted_media_type: str | None = None, renderer_context: Any = None
    ) -> bytes:
        if not isinstance(data, Report):
            raise TypeError("Le rendu Excel attend un rapport.")
        return excel.render(data)


class ReportContentNegotiation(DefaultContentNegotiation):
    """An unknown ``?format=`` is a 400 on ``format`` (DRF would answer 404)."""

    def select_renderer(
        self, request: Any, renderers: Any, format_suffix: str | None = None
    ) -> Any:
        requested = request.query_params.get(self.settings.URL_FORMAT_OVERRIDE)
        if requested is not None and requested not in {r.format for r in renderers}:
            raise ValidationError({"format": [FORMAT_MESSAGE]})
        return super().select_renderer(request, renderers, format_suffix)
