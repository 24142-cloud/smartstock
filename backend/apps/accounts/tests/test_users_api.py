"""``users/`` endpoints (administrators): list, create, edit, deactivate, set password."""

from __future__ import annotations

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts import services
from apps.accounts.models import Role, User
from apps.accounts.tests.factories import UserFactory
from apps.core.exceptions import DomainError
from apps.core.models import AuditAction, AuditLog

pytestmark = pytest.mark.django_db

USERS = "/api/v1/users/"
STRONG = "Mot-de-passe-solide-2027"


def _detail(user: User) -> str:
    return f"{USERS}{user.pk}/"


@pytest.fixture
def admin_client(api_client: APIClient, admin_user: User) -> APIClient:
    api_client.force_authenticate(admin_user)
    return api_client


def test_list_is_paginated_with_the_user_shape(admin_client: APIClient) -> None:
    UserFactory.create_batch(3)

    response = admin_client.get(USERS)

    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 4
    assert {"is_active", "date_joined", "role_display", "full_name"} <= set(body["results"][0])


def test_list_runs_a_constant_number_of_queries(admin_client: APIClient) -> None:
    UserFactory.create_batch(3)
    with CaptureQueriesContext(connection) as few:
        admin_client.get(USERS)
    UserFactory.create_batch(10)
    with CaptureQueriesContext(connection) as many:
        admin_client.get(USERS)

    assert len(many) == len(few) <= 2


def test_list_filters_and_search(admin_client: APIClient) -> None:
    UserFactory(first_name="Khadijetou", last_name="Ely", role=Role.MANAGER)
    UserFactory(role=Role.MANAGER, is_active=False)

    by_role = admin_client.get(USERS, {"role": "ADMIN"}).json()
    inactive = admin_client.get(USERS, {"is_active": "false"}).json()
    found = admin_client.get(USERS, {"search": "khadij"}).json()
    ordered = admin_client.get(USERS, {"ordering": "-email"}).json()

    assert by_role["count"] == 1
    assert inactive["count"] == 1
    assert [u["last_name"] for u in found["results"]] == ["Ely"]
    emails = [u["email"] for u in ordered["results"]]
    assert emails == sorted(emails, reverse=True)


def test_admin_creates_user_with_role(admin_client: APIClient) -> None:
    response = admin_client.post(
        USERS,
        {
            "email": "Fatimetou.Cheikh@SmartStock.mr",
            "first_name": "Fatimetou",
            "last_name": "Cheikh",
            "phone": "+22246001122",
            "role": "MANAGER",
            "password": STRONG,
        },
    )

    assert response.status_code == 201
    assert response.json()["email"] == "fatimetou.cheikh@smartstock.mr"
    assert "password" not in response.json()
    user = User.objects.get(email="fatimetou.cheikh@smartstock.mr")
    assert user.check_password(STRONG)
    entry = AuditLog.objects.get(action=AuditAction.CREATE)
    assert entry.target_id == user.pk
    assert "password" not in entry.changes
    assert STRONG not in str(entry.changes)


def test_create_refuses_duplicate_email_and_weak_password(admin_client: APIClient) -> None:
    UserFactory(email="pris@smartstock.mr")

    response = admin_client.post(
        USERS,
        {
            "email": "PRIS@smartstock.mr",
            "first_name": "A",
            "last_name": "B",
            "role": "MANAGER",
            "password": STRONG,
        },
    )
    weak = admin_client.post(
        USERS,
        {
            "email": "nouveau@smartstock.mr",
            "first_name": "A",
            "last_name": "B",
            "role": "MANAGER",
            "password": "12345678",
        },
    )

    assert response.status_code == 400
    assert response.json()["errors"]["email"] == ["Un compte utilise déjà cette adresse email."]
    assert weak.status_code == 400
    assert "password" in weak.json()["errors"]


def test_change_role(admin_client: APIClient) -> None:
    user = UserFactory(role=Role.MANAGER)
    refresh = RefreshToken.for_user(user)

    response = admin_client.patch(_detail(user), {"role": "ADMIN", "last_name": "Salem"})

    assert response.status_code == 200
    assert response.json()["role"] == "ADMIN"
    assert response.json()["last_name"] == "Salem"
    entry = AuditLog.objects.get(action=AuditAction.UPDATE)
    assert entry.changes["role"] == ["MANAGER", "ADMIN"]
    client = APIClient()
    assert client.post("/api/v1/auth/refresh/", {"refresh": str(refresh)}).status_code == 401


def test_put_is_not_allowed(admin_client: APIClient) -> None:
    user = UserFactory()

    assert admin_client.put(_detail(user), {}).status_code == 405


def test_delete_deactivates_and_revokes_tokens(admin_client: APIClient) -> None:
    user = UserFactory()
    refresh = RefreshToken.for_user(user)

    deleted = admin_client.delete(_detail(user))

    assert deleted.status_code == 204
    user.refresh_from_db()
    assert not user.is_active
    assert User.objects.filter(pk=user.pk).exists()
    assert APIClient().post("/api/v1/auth/refresh/", {"refresh": str(refresh)}).status_code == 401
    assert AuditLog.objects.filter(action=AuditAction.ARCHIVE, target_id=user.pk).exists()

    reactivated = admin_client.patch(_detail(user), {"is_active": True})

    assert reactivated.status_code == 200
    assert reactivated.json()["is_active"] is True
    assert AuditLog.objects.filter(
        action=AuditAction.UPDATE, target_id=user.pk, changes__is_active=[False, True]
    ).exists()


def test_patch_is_active_false_deactivates(admin_client: APIClient) -> None:
    user = UserFactory()

    response = admin_client.patch(_detail(user), {"is_active": False})

    assert response.status_code == 200
    assert response.json()["is_active"] is False
    assert AuditLog.objects.filter(action=AuditAction.ARCHIVE).exists()


def test_cannot_deactivate_or_demote_oneself(admin_client: APIClient, admin_user: User) -> None:
    UserFactory(role=Role.ADMIN)  # another admin: the self rule applies on its own

    deleted = admin_client.delete(_detail(admin_user))
    demoted = admin_client.patch(_detail(admin_user), {"role": "MANAGER"})
    disabled = admin_client.patch(_detail(admin_user), {"is_active": False})

    for response in (deleted, demoted, disabled):
        assert response.status_code == 409
        assert response.json()["type"] == "conflict"
        assert "votre propre compte" in response.json()["detail"]
    admin_user.refresh_from_db()
    assert admin_user.is_active
    assert admin_user.role == Role.ADMIN


def test_cannot_deactivate_last_admin_409(manager_user: User) -> None:
    """Defence in depth: through the API an admin always hits the « own account » rule
    first, but the service refuses to leave the system without an active admin."""
    only_admin = UserFactory(role=Role.ADMIN)
    UserFactory(role=Role.ADMIN, is_active=False)

    with pytest.raises(DomainError, match="dernier administrateur actif"):
        services.deactivate_user(actor=manager_user, user=only_admin, request=None)  # pyright: ignore[reportArgumentType]
    with pytest.raises(DomainError, match="dernier administrateur actif"):
        services.update_user(
            actor=manager_user,
            user=only_admin,
            data={"role": Role.MANAGER},
            request=None,  # pyright: ignore[reportArgumentType]
        )

    only_admin.refresh_from_db()
    assert only_admin.is_active
    assert only_admin.role == Role.ADMIN


def test_admin_sets_password(admin_client: APIClient) -> None:
    user = UserFactory()
    refresh = RefreshToken.for_user(user)

    response = admin_client.post(f"{_detail(user)}set-password/", {"new_password": STRONG})

    assert response.status_code == 204
    user.refresh_from_db()
    assert user.check_password(STRONG)
    assert APIClient().post("/api/v1/auth/refresh/", {"refresh": str(refresh)}).status_code == 401
    entry = AuditLog.objects.get(action=AuditAction.PASSWORD_CHANGE)
    assert entry.target_id == user.pk
    assert entry.changes == {"by_admin": True}


def test_django_superuser_cannot_be_managed_from_the_app(admin_client: APIClient) -> None:
    technical = User.objects.create_superuser(email="root@smartstock.mr", password=STRONG)

    for response in (
        admin_client.post(
            f"{_detail(technical)}set-password/", {"new_password": "Autre-secret-2027"}
        ),
        admin_client.patch(_detail(technical), {"role": Role.MANAGER}, format="json"),
        admin_client.delete(_detail(technical)),
    ):
        assert response.status_code == 403
        assert "administration Django" in response.json()["detail"]
    technical.refresh_from_db()
    assert technical.check_password(STRONG)
    assert technical.is_active
    assert technical.role == Role.ADMIN
    assert not AuditLog.objects.filter(target_id=technical.pk).exists()


def test_set_password_validates(admin_client: APIClient) -> None:
    user = UserFactory()

    response = admin_client.post(f"{_detail(user)}set-password/", {"new_password": "court"})

    assert response.status_code == 400
    assert "new_password" in response.json()["errors"]


def test_unknown_user_is_404(admin_client: APIClient) -> None:
    response = admin_client.get(f"{USERS}999999/")

    assert response.status_code == 404
    assert response.json()["type"] == "not_found"
