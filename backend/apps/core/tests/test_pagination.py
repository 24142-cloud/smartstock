import pytest
from rest_framework.test import APIClient

pytestmark = pytest.mark.urls("apps.core.tests.urls")

URL = "/api/v1/test/numbers/"


def test_default_page_size_is_25(api_client: APIClient) -> None:
    body = api_client.get(URL).json()

    assert set(body) == {"count", "next", "previous", "results"}
    assert body["count"] == 130
    assert body["results"] == list(range(1, 26))
    assert body["previous"] is None
    assert "page=2" in body["next"]


def test_page_size_parameter(api_client: APIClient) -> None:
    body = api_client.get(URL, {"page": 2, "page_size": 50}).json()

    assert body["results"][0] == 51
    assert len(body["results"]) == 50


def test_page_size_is_capped_at_100(api_client: APIClient) -> None:
    body = api_client.get(URL, {"page_size": 500}).json()

    assert len(body["results"]) == 100


def test_page_past_the_end_is_404(api_client: APIClient) -> None:
    response = api_client.get(URL, {"page": 99})

    assert response.status_code == 404
    assert response.json() == {
        "type": "not_found",
        "detail": "Cette page n'existe pas.",
        "errors": {},
    }
