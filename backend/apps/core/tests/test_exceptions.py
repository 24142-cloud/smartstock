"""Every error has the standard format {type, detail, errors} (docs/api/endpoints.md § 1.5)."""

import pytest
from rest_framework.test import APIClient

pytestmark = [pytest.mark.urls("apps.core.tests.urls"), pytest.mark.django_db]

RAISE = "/api/v1/test/raise/"


def test_field_errors_nested_lines_and_non_field_errors(api_client: APIClient) -> None:
    response = api_client.post(
        "/api/v1/test/validation/",
        {"supplier": "x", "lines": [{"product": 1, "quantity": 2}, {"product": 0}]},
    )

    assert response.status_code == 400
    body = response.json()
    assert body["type"] == "validation_error"
    assert body["detail"] == "Certains champs sont invalides."
    assert set(body["errors"]) == {"supplier", "lines"}
    assert set(body["errors"]["lines"]) == {"1"}
    assert set(body["errors"]["lines"]["1"]) == {"product", "quantity"}


def test_non_field_validation_error(api_client: APIClient) -> None:
    response = api_client.post(
        "/api/v1/test/validation/", {"supplier": 0, "lines": [{"product": 1, "quantity": 1}]}
    )

    assert response.status_code == 400
    assert response.json()["errors"] == {"non_field_errors": ["Fournisseur inconnu."]}


def test_parse_error(api_client: APIClient) -> None:
    response = api_client.post(
        "/api/v1/test/validation/", data="{oops", content_type="application/json"
    )

    assert response.status_code == 400
    assert response.json()["type"] == "parse_error"


def test_unsupported_media_type(api_client: APIClient) -> None:
    response = api_client.post("/api/v1/test/validation/", data="a=1", content_type="text/plain")

    assert response.status_code == 415
    assert response.json()["type"] == "unsupported_media_type"


def test_not_authenticated_keeps_www_authenticate(api_client: APIClient) -> None:
    response = api_client.get("/api/v1/test/protected/")

    assert response.status_code == 401
    assert response.json()["type"] == "not_authenticated"
    assert response["WWW-Authenticate"].startswith("Bearer")


def test_invalid_jwt_is_authentication_failed(api_client: APIClient) -> None:
    api_client.credentials(HTTP_AUTHORIZATION="Bearer not-a-token")

    response = api_client.get("/api/v1/test/protected/")

    assert response.status_code == 401
    body = response.json()
    assert body["type"] == "authentication_failed"
    assert isinstance(body["detail"], str)
    assert body["errors"] == {}


def test_method_not_allowed(api_client: APIClient) -> None:
    response = api_client.delete("/api/v1/test/validation/")

    assert response.status_code == 405
    assert response.json()["type"] == "method_not_allowed"


@pytest.mark.parametrize(
    ("kind", "status", "error_type", "detail", "errors"),
    [
        (
            "conflict",
            409,
            "conflict",
            "Stock insuffisant : 42 unités disponibles.",
            {"quantity": ["Stock insuffisant : 42 unités disponibles."]},
        ),
        ("conflict_plain", 409, "conflict", "Une analyse est déjà en cours.", {}),
        ("django_404", 404, "not_found", None, {}),
        (
            "django_403",
            403,
            "permission_denied",
            "Vous n'avez pas les droits nécessaires pour cette action.",
            {},
        ),
        (
            "permission",
            403,
            "permission_denied",
            "Vous n'avez pas les droits nécessaires pour cette action.",
            {},
        ),
        ("permission_custom", 403, "permission_denied", "Réservé aux administrateurs.", {}),
        ("throttled", 429, "throttled", "Trop de requêtes. Réessayez dans 13 secondes.", {}),
        ("throttled_no_wait", 429, "throttled", "Trop de requêtes. Réessayez plus tard.", {}),
        ("jwt_like", 401, "authentication_failed", "Le jeton est invalide ou expiré.", {}),
        ("list_detail", 500, "error", "Premier message.", {}),
        (
            "unexpected",
            500,
            "server_error",
            "Une erreur inattendue est survenue. Réessayez plus tard.",
            {},
        ),
    ],
)
def test_error_kinds(
    api_client: APIClient,
    kind: str,
    status: int,
    error_type: str,
    detail: str | None,
    errors: dict[str, list[str]],
) -> None:
    response = api_client.get(RAISE, {"kind": kind})

    assert response.status_code == status
    body = response.json()
    assert body["type"] == error_type
    if detail is not None:
        assert body["detail"] == detail
    assert body["errors"] == errors


def test_django_validation_error_maps_fields(api_client: APIClient) -> None:
    response = api_client.get(RAISE, {"kind": "django_validation"})

    assert response.status_code == 400
    assert response.json()["errors"] == {"email": ["Adresse déjà utilisée."]}


def test_empty_list_detail_falls_back_to_default(api_client: APIClient) -> None:
    response = api_client.get(RAISE, {"kind": "empty_list_detail"})

    assert response.json()["detail"]


def test_throttled_sets_retry_after(api_client: APIClient) -> None:
    response = api_client.get(RAISE, {"kind": "throttled"})

    assert response["Retry-After"] == "13"


def test_unknown_api_url_is_json_404(api_client: APIClient) -> None:
    response = api_client.get("/api/v1/does-not-exist/")

    assert response.status_code == 404
    assert response.json() == {
        "type": "not_found",
        "detail": "Ressource introuvable.",
        "errors": {},
    }


def test_unknown_non_api_url_is_html_404(api_client: APIClient) -> None:
    response = api_client.get("/nothing-here/")

    assert response.status_code == 404
    assert response["Content-Type"].startswith("text/html")
