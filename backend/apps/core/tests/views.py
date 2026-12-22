"""Test-only views that raise each kind of error (wired by ``tests/urls.py``)."""

from typing import Any, NoReturn

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import exceptions, serializers
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import DomainError
from apps.core.pagination import StandardPagination
from apps.core.permissions import IsAuthenticatedStaff


class LineSerializer(serializers.Serializer):
    product = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1)


class OrderSerializer(serializers.Serializer):
    supplier = serializers.IntegerField()
    lines = LineSerializer(many=True)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["supplier"] == 0:
            raise serializers.ValidationError("Fournisseur inconnu.")
        return attrs


class ValidationView(APIView):
    permission_classes = [AllowAny]

    def post(self, request: Request) -> Response:
        serializer = OrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.validated_data)


class RaiseView(APIView):
    """GET ?kind=… raises the matching exception."""

    permission_classes = [AllowAny]

    def get(self, request: Request) -> NoReturn:
        kind = request.query_params.get("kind")
        errors: dict[str, Exception] = {
            "conflict": DomainError("Stock insuffisant : 42 unités disponibles.", field="quantity"),
            "conflict_plain": DomainError("Une analyse est déjà en cours."),
            "django_404": Http404(),
            "django_403": DjangoPermissionDenied(),
            "django_validation": DjangoValidationError({"email": ["Adresse déjà utilisée."]}),
            "permission": exceptions.PermissionDenied(),
            "permission_custom": exceptions.PermissionDenied("Réservé aux administrateurs."),
            "throttled": exceptions.Throttled(wait=12.3),
            "throttled_no_wait": exceptions.Throttled(),
            "jwt_like": exceptions.AuthenticationFailed(
                {"detail": "Le jeton est invalide ou expiré.", "code": "token_not_valid"}
            ),
            "list_detail": exceptions.APIException(["Premier message.", "Second."]),
            "empty_list_detail": exceptions.APIException([]),
            "unexpected": RuntimeError("boom"),
        }
        raise errors[str(kind)]


class ProtectedView(APIView):
    permission_classes = [IsAuthenticatedStaff]

    def get(self, request: Request) -> Response:
        return Response({"ok": True})


class NumbersView(APIView):
    permission_classes = [AllowAny]

    def get(self, request: Request) -> Response:
        paginator = StandardPagination()
        page = paginator.paginate_queryset(list(range(1, 131)), request, view=self)
        return paginator.get_paginated_response(page)
