"""``auth/`` endpoints: login, refresh rotation, logout blacklist, me, change password."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.cache import cache
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.test import APIClient
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts import services
from apps.accounts.models import Role, User
from apps.accounts.tests.factories import UserFactory
from apps.core.models import AuditAction, AuditLog

pytestmark = pytest.mark.django_db

PASSWORD = "Mot-de-passe-solide-42"
LOGIN = "/api/v1/auth/login/"
REFRESH = "/api/v1/auth/refresh/"
LOGOUT = "/api/v1/auth/logout/"
ME = "/api/v1/auth/me/"
CHANGE_PASSWORD = "/api/v1/auth/change-password/"


@pytest.fixture(autouse=True)
def _clear_throttle() -> None:
    cache.clear()


def _login(client: APIClient, email: str, password: str = PASSWORD) -> Any:
    return client.post(LOGIN, {"email": email, "password": password})


def _bearer(client: APIClient, access: str) -> APIClient:
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    return client


# ─── Login ────────────────────────────────────────────────────────────


def test_login_success_returns_tokens_and_logs(api_client: APIClient) -> None:
    user = UserFactory(email="mariem@smartstock.mr", role=Role.ADMIN)

    response = _login(api_client, "Mariem@SmartStock.mr")

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"access", "refresh", "user"}
    assert body["user"]["email"] == "mariem@smartstock.mr"
    assert body["user"]["role"] == "ADMIN"
    assert body["user"]["role_display"] == "Administrateur"
    assert body["user"]["full_name"] == user.full_name
    user.refresh_from_db()
    assert user.last_login is not None
    entry = AuditLog.objects.get(action=AuditAction.LOGIN)
    assert entry.actor == user
    assert entry.ip == "127.0.0.1"


def test_login_wrong_password_401_and_logs_failure(api_client: APIClient) -> None:
    user = UserFactory(email="ahmed@smartstock.mr")

    response = _login(api_client, "ahmed@smartstock.mr", "mauvais-mot-de-passe")

    assert response.status_code == 401
    assert response.json() == {
        "type": "authentication_failed",
        "detail": "Email ou mot de passe incorrect.",
        "errors": {},
    }
    entry = AuditLog.objects.get(action=AuditAction.LOGIN_FAILED)
    assert entry.actor is None
    assert entry.target_id == user.pk
    assert "mauvais" not in str(entry.changes)


def test_unknown_email_gets_the_same_message(api_client: APIClient) -> None:
    response = _login(api_client, "personne@smartstock.mr")

    assert response.status_code == 401
    assert response.json()["detail"] == "Email ou mot de passe incorrect."
    assert AuditLog.objects.get().target_repr == "personne@smartstock.mr"


def test_login_inactive_user_401(api_client: APIClient) -> None:
    UserFactory(email="ancien@smartstock.mr", is_active=False)

    response = _login(api_client, "ancien@smartstock.mr")

    assert response.status_code == 401
    assert response.json()["detail"] == "Email ou mot de passe incorrect."


def test_missing_field_is_400(api_client: APIClient) -> None:
    response = api_client.post(LOGIN, {"email": "a@smartstock.mr"})

    assert response.status_code == 400
    assert response.json()["type"] == "validation_error"
    assert "password" in response.json()["errors"]


def test_login_throttled_after_5_attempts_429(api_client: APIClient) -> None:
    UserFactory(email="ahmed@smartstock.mr")
    for _ in range(5):
        assert _login(api_client, "ahmed@smartstock.mr", "faux").status_code == 401

    response = _login(api_client, "ahmed@smartstock.mr")

    assert response.status_code == 429
    assert response.json()["type"] == "throttled"
    assert response.json()["detail"].startswith("Trop de requêtes. Réessayez dans")
    assert "Retry-After" in response.headers


def test_throttle_counts_per_forwarded_client_ip(api_client: APIClient, settings: Any) -> None:
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}
    UserFactory(email="ahmed@smartstock.mr")
    for _ in range(5):
        api_client.post(
            LOGIN,
            {"email": "ahmed@smartstock.mr", "password": "faux"},
            HTTP_X_FORWARDED_FOR="10.0.0.1",
        )

    other_browser = api_client.post(
        LOGIN,
        {"email": "ahmed@smartstock.mr", "password": PASSWORD},
        HTTP_X_FORWARDED_FOR="10.0.0.2",
    )

    assert other_browser.status_code == 200
    assert AuditLog.objects.filter(action=AuditAction.LOGIN).get().ip == "10.0.0.2"


def test_login_is_throttled_per_account_whatever_the_ip(
    api_client: APIClient, settings: Any
) -> None:
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}
    UserFactory(email="ahmed@smartstock.mr")
    for attempt in range(10):
        api_client.post(
            LOGIN,
            {"email": "Ahmed@smartstock.mr", "password": "faux"},
            HTTP_X_FORWARDED_FOR=f"10.0.1.{attempt}",
        )

    response = api_client.post(
        LOGIN,
        {"email": "ahmed@smartstock.mr", "password": PASSWORD},
        HTTP_X_FORWARDED_FOR="10.0.2.1",
    )

    assert response.status_code == 429
    other_account = api_client.post(
        LOGIN, {"email": "autre@smartstock.mr", "password": "x"}, HTTP_X_FORWARDED_FOR="10.0.2.2"
    )
    assert other_account.status_code == 401


# ─── Refresh and logout ───────────────────────────────────────────────


def test_refresh_rotates_and_blacklists_old(api_client: APIClient) -> None:
    UserFactory(email="ahmed@smartstock.mr")
    tokens = _login(api_client, "ahmed@smartstock.mr").json()

    rotated = api_client.post(REFRESH, {"refresh": tokens["refresh"]})

    assert rotated.status_code == 200
    assert set(rotated.json()) == {"access", "refresh"}
    assert rotated.json()["refresh"] != tokens["refresh"]
    replay = api_client.post(REFRESH, {"refresh": tokens["refresh"]})
    assert replay.status_code == 401
    assert replay.json()["detail"] == "Session expirée ou révoquée. Reconnectez-vous."
    assert api_client.post(REFRESH, {"refresh": rotated.json()["refresh"]}).status_code == 200


def test_refresh_token_is_single_use_even_without_the_access_check() -> None:
    """The blacklist entry is created once: a second rotation of the same token fails."""
    user = UserFactory()
    raw = str(RefreshToken.for_user(user))

    services.refresh_tokens(raw)

    with pytest.raises(AuthenticationFailed):
        services.refresh_tokens(raw)
    assert BlacklistedToken.objects.filter(token__user=user).count() == 1


def test_refresh_refuses_garbage_and_deactivated_users(api_client: APIClient) -> None:
    user = UserFactory(email="ahmed@smartstock.mr")
    tokens = _login(api_client, "ahmed@smartstock.mr").json()
    assert api_client.post(REFRESH, {"refresh": "pas-un-jeton"}).status_code == 401

    User.objects.filter(pk=user.pk).update(is_active=False)

    assert api_client.post(REFRESH, {"refresh": tokens["refresh"]}).status_code == 401


def test_logout_blacklists_refresh(api_client: APIClient) -> None:
    user = UserFactory(email="ahmed@smartstock.mr")
    tokens = _login(api_client, "ahmed@smartstock.mr").json()

    response = _bearer(api_client, tokens["access"]).post(LOGOUT, {"refresh": tokens["refresh"]})

    assert response.status_code == 204
    assert api_client.post(REFRESH, {"refresh": tokens["refresh"]}).status_code == 401
    assert AuditLog.objects.filter(action=AuditAction.LOGOUT, actor=user).exists()


def test_logout_refuses_another_users_token(api_client: APIClient) -> None:
    UserFactory(email="ahmed@smartstock.mr")
    UserFactory(email="mariem@smartstock.mr")
    mine = _login(api_client, "ahmed@smartstock.mr").json()
    theirs = _login(api_client, "mariem@smartstock.mr").json()

    response = _bearer(api_client, mine["access"]).post(LOGOUT, {"refresh": theirs["refresh"]})

    assert response.status_code == 401
    assert api_client.post(REFRESH, {"refresh": theirs["refresh"]}).status_code == 200


def test_logout_needs_authentication(api_client: APIClient) -> None:
    assert api_client.post(LOGOUT, {"refresh": "x"}).status_code == 401


# ─── Me ───────────────────────────────────────────────────────────────


def test_me_returns_the_user_me_shape(api_client: APIClient, manager_user: User) -> None:
    api_client.force_authenticate(manager_user)

    response = api_client.get(ME)

    assert response.status_code == 200
    assert set(response.json()) == {
        "id",
        "email",
        "first_name",
        "last_name",
        "full_name",
        "phone",
        "role",
        "role_display",
        "last_login",
    }
    assert response.json()["role_display"] == "Gestionnaire de stock"


def test_me_needs_authentication(api_client: APIClient) -> None:
    response = api_client.get(ME)

    assert response.status_code == 401
    assert response.json()["type"] == "not_authenticated"


def test_me_patch_profile(api_client: APIClient, manager_user: User) -> None:
    api_client.force_authenticate(manager_user)

    response = api_client.patch(ME, {"first_name": "Aïcha", "phone": "+22245112233"})

    assert response.status_code == 200
    assert response.json()["first_name"] == "Aïcha"
    manager_user.refresh_from_db()
    assert manager_user.phone == "+22245112233"
    entry = AuditLog.objects.get(action=AuditAction.UPDATE)
    assert entry.changes["first_name"][1] == "Aïcha"


@pytest.mark.parametrize("field", ["email", "role", "is_active"])
def test_me_cannot_change_role_or_email(
    api_client: APIClient, manager_user: User, field: str
) -> None:
    api_client.force_authenticate(manager_user)
    value: Any = {"email": "x@smartstock.mr", "role": "ADMIN", "is_active": False}[field]

    response = api_client.patch(ME, {field: value})

    assert response.status_code == 400
    assert field in response.json()["errors"]
    manager_user.refresh_from_db()
    assert manager_user.role == Role.MANAGER
    assert manager_user.is_active


def test_patch_me_validates_the_phone(api_client: APIClient, manager_user: User) -> None:
    api_client.force_authenticate(manager_user)

    response = api_client.patch(ME, {"phone": "0612345678"})

    assert response.status_code == 400
    assert response.json()["errors"]["phone"] == [
        "Saisissez un numéro au format +222 suivi de 8 chiffres."
    ]


# ─── Change password ──────────────────────────────────────────────────


def test_change_password_revokes_refresh_tokens(api_client: APIClient) -> None:
    user = UserFactory(email="ahmed@smartstock.mr")
    first = _login(api_client, "ahmed@smartstock.mr").json()
    second = _login(api_client, "ahmed@smartstock.mr").json()

    response = _bearer(api_client, first["access"]).post(
        CHANGE_PASSWORD,
        {"current_password": PASSWORD, "new_password": "Nouveau-secret-2027"},
    )

    assert response.status_code == 204
    user.refresh_from_db()
    assert user.check_password("Nouveau-secret-2027")
    for tokens in (first, second):
        assert api_client.post(REFRESH, {"refresh": tokens["refresh"]}).status_code == 401
    assert AuditLog.objects.filter(action=AuditAction.PASSWORD_CHANGE, actor=user).exists()


def test_change_password_wrong_current_400(api_client: APIClient, manager_user: User) -> None:
    api_client.force_authenticate(manager_user)

    response = api_client.post(
        CHANGE_PASSWORD, {"current_password": "faux", "new_password": "Nouveau-secret-2027"}
    )

    assert response.status_code == 400
    assert response.json()["errors"]["current_password"] == [
        "Le mot de passe actuel est incorrect."
    ]


def test_change_password_throttled_after_5_attempts_429(
    api_client: APIClient, manager_user: User
) -> None:
    api_client.force_authenticate(manager_user)
    attempt = {"current_password": "faux", "new_password": "Nouveau-secret-2027"}
    for _ in range(5):
        assert api_client.post(CHANGE_PASSWORD, attempt).status_code == 400

    response = api_client.post(CHANGE_PASSWORD, attempt)

    assert response.status_code == 429
    assert response.json()["type"] == "throttled"


def test_change_password_applies_django_validators(
    api_client: APIClient, manager_user: User
) -> None:
    api_client.force_authenticate(manager_user)

    response = api_client.post(
        CHANGE_PASSWORD, {"current_password": PASSWORD, "new_password": "123"}
    )

    assert response.status_code == 400
    messages = response.json()["errors"]["new_password"]
    assert any("10 caractères" in message for message in messages)
