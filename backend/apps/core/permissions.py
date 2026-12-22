"""Base permission classes. Every endpoint declares one of them explicitly.

| Class                   | Read                     | Write          |
|-------------------------|--------------------------|----------------|
| ``IsAuthenticatedStaff``| active Admin or Manager  | same           |
| ``IsAdminOrReadOnly``   | active Admin or Manager  | active Admin   |
| ``IsAdmin``             | active Admin             | active Admin   |
"""

from typing import Any

from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.request import Request

from apps.core.messages import PERMISSION_MESSAGE


def _is_active_user(request: Request) -> bool:
    user = request.user
    return bool(user and user.is_authenticated and user.is_active)


def _is_active_admin(request: Request) -> bool:
    return _is_active_user(request) and bool(getattr(request.user, "is_admin", False))


class IsAuthenticatedStaff(BasePermission):
    """Any active SmartStock user (Administrateur or Gestionnaire de stock)."""

    message = PERMISSION_MESSAGE

    def has_permission(self, request: Request, view: Any) -> bool:
        return _is_active_user(request)


class IsAdmin(BasePermission):
    """Administrateurs only."""

    message = PERMISSION_MESSAGE

    def has_permission(self, request: Request, view: Any) -> bool:
        return _is_active_admin(request)


class IsAdminOrReadOnly(BasePermission):
    """Every active user may read; only administrateurs may write."""

    message = PERMISSION_MESSAGE

    def has_permission(self, request: Request, view: Any) -> bool:
        if request.method in SAFE_METHODS:
            return _is_active_user(request)
        return _is_active_admin(request)
