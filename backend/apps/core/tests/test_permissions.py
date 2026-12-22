import pytest
from django.contrib.auth.base_user import AbstractBaseUser
from django.contrib.auth.models import AnonymousUser
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.accounts.models import Role
from apps.accounts.tests.factories import UserFactory
from apps.core.permissions import IsAdmin, IsAdminOrReadOnly, IsAuthenticatedStaff

pytestmark = pytest.mark.django_db

factory = APIRequestFactory()


AnyUser = AbstractBaseUser | AnonymousUser


def _request(method: str, user: AnyUser) -> Request:
    django_request = getattr(factory, method)("/api/v1/anything/")
    force_authenticate(django_request, user=user)
    request = Request(django_request)
    request.user = user
    return request


def _users() -> dict[str, AnyUser]:
    return {
        "anonymous": AnonymousUser(),
        "inactive_admin": UserFactory(role=Role.ADMIN, is_active=False),
        "manager": UserFactory(role=Role.MANAGER),
        "admin": UserFactory(role=Role.ADMIN),
    }


@pytest.mark.parametrize(
    ("permission", "method", "allowed"),
    [
        (IsAuthenticatedStaff, "get", {"manager", "admin"}),
        (IsAuthenticatedStaff, "post", {"manager", "admin"}),
        (IsAdmin, "get", {"admin"}),
        (IsAdmin, "post", {"admin"}),
        (IsAdminOrReadOnly, "get", {"manager", "admin"}),
        (IsAdminOrReadOnly, "post", {"admin"}),
        (IsAdminOrReadOnly, "delete", {"admin"}),
    ],
)
def test_permission_matrix(permission: type, method: str, allowed: set[str]) -> None:
    for name, user in _users().items():
        granted = permission().has_permission(_request(method, user), view=None)
        assert granted is (name in allowed), f"{permission.__name__} {method} {name}"


def test_denial_message_is_french() -> None:
    assert IsAdmin.message == "Vous n'avez pas les droits nécessaires pour cette action."
