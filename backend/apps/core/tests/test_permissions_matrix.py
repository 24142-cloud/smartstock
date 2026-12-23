"""Every endpoint for every role (``endpoints.md`` § 15): 401 anonymous, 403 or allowed."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.accounts.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

ALL = {"ADMIN", "MANAGER"}
ADMIN = {"ADMIN"}

# (method, path, body, roles allowed). ``{target}`` is a manager account to act on.
ENDPOINTS: list[tuple[str, str, dict[str, Any], set[str]]] = [
    ("get", "/api/v1/auth/me/", {}, ALL),
    ("patch", "/api/v1/auth/me/", {"first_name": "Nouveau"}, ALL),
    ("get", "/api/v1/settings/public/", {}, ALL),
    ("get", "/api/v1/settings/", {}, ADMIN),
    ("patch", "/api/v1/settings/", {"company_name": "SmartStock SA"}, ADMIN),
    ("get", "/api/v1/users/", {}, ADMIN),
    (
        "post",
        "/api/v1/users/",
        {
            "email": "nouveau@smartstock.mr",
            "first_name": "Sidi",
            "last_name": "Ould",
            "role": "MANAGER",
            "password": "Mot-de-passe-solide-2027",
        },
        ADMIN,
    ),
    ("get", "/api/v1/users/{target}/", {}, ADMIN),
    ("patch", "/api/v1/users/{target}/", {"last_name": "Salem"}, ADMIN),
    ("delete", "/api/v1/users/{target}/", {}, ADMIN),
    (
        "post",
        "/api/v1/users/{target}/set-password/",
        {"new_password": "Mot-de-passe-solide-2027"},
        ADMIN,
    ),
]
SUCCESS = {"get": 200, "patch": 200, "post": 201, "delete": 204}


@pytest.mark.parametrize(("method", "path", "body", "allowed"), ENDPOINTS)
@pytest.mark.parametrize("role", ["anonymous", "MANAGER", "ADMIN"])
def test_endpoint_role_matrix(
    method: str, path: str, body: dict[str, Any], allowed: set[str], role: str
) -> None:
    cache.clear()
    target = UserFactory(role=Role.MANAGER)
    client = APIClient()
    if role != "anonymous":
        user: User = UserFactory(role=role)
        client.force_authenticate(user)

    response = getattr(client, method)(path.format(target=target.pk), body, format="json")

    if role == "anonymous":
        expected = 401
    elif role in allowed:
        expected = 204 if path.endswith("set-password/") else SUCCESS[method]
    else:
        expected = 403
    assert response.status_code == expected, response.content
    if expected in (401, 403):
        assert response.json()["type"] in {"not_authenticated", "permission_denied"}


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/v1/auth/login/", {"email": "x@smartstock.mr", "password": "x"}),
        ("/api/v1/auth/refresh/", {"refresh": "x"}),
    ],
)
def test_public_endpoints_need_no_token(path: str, body: dict[str, str]) -> None:
    cache.clear()
    response = APIClient().post(path, body)

    assert response.status_code == 401  # bad credentials, not "authentication required"
    assert response.json()["type"] == "authentication_failed"
