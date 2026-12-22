"""JSON 500 handler for errors raised outside DRF views."""

from django.test import RequestFactory

from apps.core.views import server_error


def test_server_error_is_json_under_api() -> None:
    response = server_error(RequestFactory().get("/api/v1/products/"))

    assert response.status_code == 500
    assert b'"type": "server_error"' in response.content


def test_server_error_is_html_elsewhere() -> None:
    response = server_error(RequestFactory().get("/admin/"))

    assert response.status_code == 500
    assert response["Content-Type"].startswith("text/html")
