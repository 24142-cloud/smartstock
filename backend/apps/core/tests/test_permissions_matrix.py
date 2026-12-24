"""Every endpoint for every role (``endpoints.md`` § 15): 401 anonymous, 403 or allowed."""

from __future__ import annotations

from typing import Any

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.accounts.tests.factories import UserFactory
from apps.analytics.models import AnalyticsRun, RunModule, RunStatus
from apps.catalog.tests.factories import CategoryFactory, ProductFactory, SupplierFactory
from apps.inventory.models import Alert, AlertType
from apps.inventory.tests.helpers import order, receive

pytestmark = pytest.mark.django_db

ALL = {"ADMIN", "MANAGER"}
ADMIN = {"ADMIN"}

# (method, path, body, roles allowed). Placeholders: ``{target}`` a manager account,
# ``{category}`` / ``{supplier}`` / ``{product}`` catalog objects, ``{empty_category}`` /
# ``{empty_supplier}`` ones nothing references (deleted for good: 204), ``{stocked}`` a
# product holding stock, ``{movement}`` its entry, ``{alert}`` / ``{class_alert}`` a stock
# alert and an open ``CLASS_CHANGE`` alert, ``{order}`` a pending order of ``{product}``
# (line ``{line}``) from ``{supplier}``.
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
    ("get", "/api/v1/categories/", {}, ALL),
    ("post", "/api/v1/categories/", {"name": "Boissons"}, ADMIN),
    ("get", "/api/v1/categories/{category}/", {}, ALL),
    ("patch", "/api/v1/categories/{category}/", {"description": "Rayon sec"}, ADMIN),
    ("delete", "/api/v1/categories/{empty_category}/", {}, ADMIN),
    ("get", "/api/v1/categories/{category}/products/", {}, ALL),
    ("get", "/api/v1/suppliers/", {}, ALL),
    ("post", "/api/v1/suppliers/", {"name": "Sahel Distribution", "lead_time_days": 5}, ADMIN),
    ("get", "/api/v1/suppliers/{supplier}/", {}, ALL),
    ("get", "/api/v1/suppliers/{supplier}/supply-history/", {}, ALL),
    ("get", "/api/v1/suppliers/{supplier}/lead-time-stats/", {}, ALL),
    ("patch", "/api/v1/suppliers/{supplier}/", {"lead_time_days": 10}, ADMIN),
    ("delete", "/api/v1/suppliers/{empty_supplier}/", {}, ADMIN),
    ("get", "/api/v1/products/", {}, ALL),
    (
        "post",
        "/api/v1/products/",
        {
            "name": "Lait en poudre 400 g",
            "reference": "PRD-90001",
            "category": "{category}",
            "supplier": "{supplier}",
            "unit_price": "320.00",
            "min_threshold": 15,
        },
        ADMIN,
    ),
    ("get", "/api/v1/products/{product}/", {}, ALL),
    ("patch", "/api/v1/products/{product}/", {"unit_price": "480.00"}, ADMIN),
    ("delete", "/api/v1/products/{empty_product}/", {}, ADMIN),
    ("get", "/api/v1/products/{stocked}/movements/", {}, ALL),
    ("get", "/api/v1/products/{stocked}/stock-history/", {}, ALL),
    ("get", "/api/v1/movements/", {}, ALL),
    (
        "post",
        "/api/v1/movements/",
        {"product": "{stocked}", "movement_type": "OUT", "quantity": 1, "reason": "SALE"},
        ALL,
    ),
    (
        "post",
        "/api/v1/movements/",
        {
            "product": "{stocked}",
            "movement_type": "ADJUSTMENT",
            "quantity": -1,
            "comment": "Inventaire",
        },
        ALL,
    ),
    ("get", "/api/v1/movements/{movement}/", {}, ALL),
    ("get", "/api/v1/movements/authors/", {}, ALL),
    ("get", "/api/v1/purchase-orders/", {}, ALL),
    (
        "post",
        "/api/v1/purchase-orders/",
        {"supplier": "{supplier}", "lines": [{"product": "{product}", "quantity": 12}]},
        ALL,
    ),
    ("get", "/api/v1/purchase-orders/{order}/", {}, ALL),
    ("patch", "/api/v1/purchase-orders/{order}/", {"notes": "Relancé par téléphone"}, ALL),
    (
        "post",
        "/api/v1/purchase-orders/{order}/receive/",
        {"lines": [{"line": "{line}", "quantity": 4}]},
        ALL,
    ),
    ("post", "/api/v1/purchase-orders/{order}/cancel/", {"reason": "Doublon"}, ALL),
    ("get", "/api/v1/alerts/", {}, ALL),
    ("get", "/api/v1/alerts/{alert}/", {}, ALL),
    ("post", "/api/v1/alerts/{class_alert}/resolve/", {}, ALL),
    ("get", "/api/v1/notifications/summary/", {}, ALL),
    ("get", "/api/v1/dashboard/summary/", {}, ALL),
    ("get", "/api/v1/dashboard/movements-chart/", {}, ALL),
    ("get", "/api/v1/dashboard/top-products/", {}, ALL),
    ("get", "/api/v1/reports/stock-state/", {}, ALL),
    ("get", "/api/v1/reports/stock-state/?format=pdf", {}, ALL),
    ("get", "/api/v1/reports/product-performance/?format=xlsx", {}, ALL),
    ("get", "/api/v1/reports/movements/?date_from=2026-01-01&date_to=2026-01-31", {}, ALL),
    ("get", "/api/v1/audit-logs/", {}, ADMIN),
    ("get", "/api/v1/analytics/runs/", {}, ALL),
    ("get", "/api/v1/analytics/runs/{run}/", {}, ALL),
    ("post", "/api/v1/analytics/runs/", {"module": "ABC_XYZ"}, ADMIN),
    ("get", "/api/v1/analytics/classifications/", {}, ALL),
    ("get", "/api/v1/analytics/classifications/matrix/", {}, ALL),
    ("get", "/api/v1/analytics/classifications/pareto/", {}, ALL),
]
SUCCESS = {"get": 200, "patch": 200, "post": 201, "delete": 204}
#: Actions answering 200 or 204 to a POST.
POST_STATUS = {
    "set-password/": 204,
    "resolve/": 200,
    "receive/": 200,
    "cancel/": 200,
    "analytics/runs/": 202,
}


def _fill(value: Any, ids: dict[str, int]) -> Any:
    """Replace the placeholders of a body, nested lists and objects included; a value that
    is only a placeholder becomes the id itself."""
    if isinstance(value, dict):
        return {key: _fill(item, ids) for key, item in value.items()}
    if isinstance(value, list):
        return [_fill(item, ids) for item in value]
    if isinstance(value, str) and value.startswith("{") and value.endswith("}"):
        return ids[value[1:-1]]
    return value.format(**ids) if isinstance(value, str) else value


@pytest.mark.parametrize(("method", "path", "body", "allowed"), ENDPOINTS)
@pytest.mark.parametrize("role", ["anonymous", "MANAGER", "ADMIN"])
def test_endpoint_role_matrix(
    method: str, path: str, body: dict[str, Any], allowed: set[str], role: str
) -> None:
    cache.clear()
    product = ProductFactory()
    stocked = ProductFactory(min_threshold=5)
    pending = order(product.supplier, [(product, 10)], UserFactory(role=Role.MANAGER))
    movement = receive(stocked, 3, UserFactory(role=Role.MANAGER))  # 3 ≤ 5: LOW_STOCK alert
    ids = {
        "target": UserFactory(role=Role.MANAGER).pk,
        "category": product.category.pk,
        "supplier": product.supplier.pk,
        "product": product.pk,
        "empty_product": ProductFactory().pk,
        "order": pending.pk,
        "line": pending.lines.get().pk,
        "empty_category": CategoryFactory().pk,
        "empty_supplier": SupplierFactory().pk,
        "stocked": stocked.pk,
        "movement": movement.pk,
        "alert": Alert.objects.get(product=stocked).pk,
        "run": AnalyticsRun.objects.create(
            module=RunModule.ABC_XYZ,
            status=RunStatus.SUCCESS,
            started_at=timezone.now(),
            finished_at=timezone.now(),
        ).pk,
        "class_alert": Alert.objects.create(
            product=stocked, type=AlertType.CLASS_CHANGE, message="Passé de A à B."
        ).pk,
    }
    body = _fill(body, ids)
    client = APIClient()
    if role != "anonymous":
        user: User = UserFactory(role=role)
        client.force_authenticate(user)

    response = getattr(client, method)(path.format(**ids), body, format="json")

    if role == "anonymous":
        expected = 401
    elif role in allowed:
        action = next((key for key in POST_STATUS if method == "post" and path.endswith(key)), None)
        expected = POST_STATUS[action] if action else SUCCESS[method]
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
