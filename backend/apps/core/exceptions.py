"""Standard error format for every API error.

Every error response has the same shape (see ``docs/api/endpoints.md`` § 1.5)::

    {"type": "validation_error", "detail": "<message en français>", "errors": {"field": ["…"]}}

``errors`` is ``{}`` when the error is not about a field. Nested serializers keep their
structure (``{"lines": {"1": {"product": ["…"]}}}``).
"""

from __future__ import annotations

import logging
import math
from typing import Any, cast

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.serializers import as_serializer_error
from rest_framework.views import exception_handler

from apps.core.messages import PERMISSION_MESSAGE, SERVER_ERROR_MESSAGE, VALIDATION_MESSAGE

logger = logging.getLogger(__name__)

ErrorDetails = dict[str, Any]


_TYPES: list[tuple[type[exceptions.APIException], str]] = [
    (exceptions.ValidationError, "validation_error"),
    (exceptions.ParseError, "parse_error"),
    (exceptions.NotAuthenticated, "not_authenticated"),
    (exceptions.AuthenticationFailed, "authentication_failed"),
    (exceptions.PermissionDenied, "permission_denied"),
    (exceptions.NotFound, "not_found"),
    (exceptions.MethodNotAllowed, "method_not_allowed"),
    (exceptions.NotAcceptable, "not_acceptable"),
    (exceptions.UnsupportedMediaType, "unsupported_media_type"),
    (exceptions.Throttled, "throttled"),
]


class DomainError(Exception):
    """A business rule was violated (stock insuffisant, exécution déjà en cours…).

    Raised by services and turned into **409 Conflict** by the exception handler.
    ``field`` attaches the message to a form field so the UI can show it there.
    """

    status_code = status.HTTP_409_CONFLICT
    error_type = "conflict"

    def __init__(self, message: str, *, field: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.field = field

    def errors(self) -> ErrorDetails:
        return {self.field: [self.message]} if self.field else {}


def _units(count: int) -> str:
    return f"{count} unité" if count == 1 else f"{count} unités"


class InsufficientStockError(DomainError):
    """A movement would make the stock negative: nothing is recorded (409)."""

    def __init__(self, *, available: int, requested: int) -> None:
        demanded = "demandée" if requested == 1 else "demandées"
        available_text = "disponible" if available <= 1 else "disponibles"
        super().__init__(
            f"Stock insuffisant : {_units(available)} {available_text}, {requested} {demanded}.",
            field="quantity",
        )
        self.available = available
        self.requested = requested


class ArchivedObjectError(DomainError):
    """The operation targets an archived object (409)."""


class ServiceUnavailable(exceptions.APIException):
    """A dependency (database, Redis) is unreachable → 503, with one entry per failure."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Service temporairement indisponible."
    default_code = "service_unavailable"

    def __init__(self, detail: str, errors: dict[str, list[str]]) -> None:
        super().__init__(detail)
        self.errors = errors


def error_payload(error_type: str, detail: str, errors: ErrorDetails | None = None) -> ErrorDetails:
    """Build the body of an error response."""
    return {"type": error_type, "detail": detail, "errors": errors or {}}


def _stringify(value: Any) -> Any:
    """Turn DRF ``ErrorDetail`` trees into plain JSON; list of child errors → dict by index."""
    if isinstance(value, dict):
        return {str(key): _stringify(item) for key, item in value.items()}
    if isinstance(value, list):
        if any(isinstance(item, dict) for item in value):
            return {str(index): _stringify(item) for index, item in enumerate(value) if item}
        return [str(item) for item in value]
    return [str(value)]


def _error_type(exc: exceptions.APIException) -> str:
    for exc_class, error_type in _TYPES:
        if isinstance(exc, exc_class):
            return error_type
    return str(exc.default_code)


def _detail_message(exc: exceptions.APIException) -> str:
    if isinstance(exc, exceptions.Throttled):
        wait = getattr(exc, "wait", None)  # untyped in the DRF stubs
        if wait is None:
            return "Trop de requêtes. Réessayez plus tard."
        return f"Trop de requêtes. Réessayez dans {math.ceil(wait)} secondes."
    if isinstance(exc, exceptions.PermissionDenied):
        return (
            PERMISSION_MESSAGE
            if exc.detail == exceptions.PermissionDenied.default_detail
            else str(exc.detail)
        )
    detail = exc.detail
    if isinstance(detail, dict):  # e.g. SimpleJWT: {"detail": …, "code": …, "messages": […]}
        detail = cast(dict[str, Any], detail).get("detail", exc.default_detail)
    if isinstance(detail, list):
        detail = detail[0] if detail else exc.default_detail
    return str(detail)


def _to_api_exception(exc: Exception) -> Exception:
    """Map Django's own exceptions to their DRF equivalents."""
    if isinstance(exc, Http404):
        return exceptions.NotFound()
    if isinstance(exc, DjangoPermissionDenied):
        return exceptions.PermissionDenied()
    if isinstance(exc, DjangoValidationError):
        return exceptions.ValidationError(as_serializer_error(exc))
    return exc


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    """DRF ``EXCEPTION_HANDLER``: every error gets the standard format."""
    if isinstance(exc, DomainError):
        return Response(
            error_payload(exc.error_type, exc.message, exc.errors()), status=exc.status_code
        )

    exc = _to_api_exception(exc)
    if isinstance(exc, exceptions.APIException):
        response = exception_handler(exc, context)  # keeps WWW-Authenticate, Retry-After
        if response is None:  # pragma: no cover — DRF handles every APIException
            response = Response(status=exc.status_code)
        if isinstance(exc, exceptions.ValidationError):
            errors = _stringify(exc.detail)
            if isinstance(errors, list):
                errors = {"non_field_errors": errors}
            response.data = error_payload("validation_error", VALIDATION_MESSAGE, errors)
        else:
            errors = getattr(exc, "errors", None)
            response.data = error_payload(_error_type(exc), _detail_message(exc), errors)
        return response

    logger.exception("Unhandled API error", exc_info=exc)
    return Response(
        error_payload("server_error", SERVER_ERROR_MESSAGE),
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
