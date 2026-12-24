"""``movements/``, ``products/{id}/movements/`` and ``products/{id}/stock-history/``
(``endpoints.md`` § 6 and 7)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import pytest
import time_machine
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.accounts.tests.factories import UserFactory
from apps.catalog.models import Product
from apps.catalog.tests.factories import ProductFactory, SupplierFactory
from apps.inventory.models import StockMovement
from apps.inventory.tests.helpers import adjust, receive, sell, stocked

pytestmark = pytest.mark.django_db

URL = "/api/v1/movements/"


def _post(client: APIClient, **body: Any) -> Any:
    return client.post(URL, body, format="json")


def _errors(response: Any) -> dict[str, list[str]]:
    assert response.status_code == 400, response.content
    body = response.json()
    assert body["type"] == "validation_error"
    return body["errors"]


# ─── Create ───────────────────────────────────────────────────────────


def test_create_out_returns_the_movement(manager_client: APIClient, manager_user: User) -> None:
    product = stocked(42, manager_user, name="Riz parfumé 5 kg")

    response = _post(
        manager_client, product=product.pk, movement_type="OUT", quantity=8, reason="SALE"
    )

    assert response.status_code == 201, response.content
    body = response.json()
    assert body["product"] == {
        "id": product.pk,
        "reference": product.reference,
        "name": "Riz parfumé 5 kg",
    }
    assert body["movement_type_display"] == "Sortie"
    assert body["reason_display"] == "Vente"
    assert (body["quantity"], body["quantity_after"]) == (8, 34)
    assert body["supplier"] is None
    assert body["created_by"]["id"] == manager_user.pk
    product.refresh_from_db()
    assert product.quantity == 34


def test_in_requires_supplier(manager_client: APIClient) -> None:
    """The supplier of an entry is required in the table: it defaults to the product's."""
    product = ProductFactory()
    other = SupplierFactory(name="Comptoir du Fleuve")

    default = _post(manager_client, product=product.pk, movement_type="IN", quantity=10)
    chosen = _post(
        manager_client, product=product.pk, movement_type="IN", quantity=5, supplier=other.pk
    )

    assert default.json()["supplier"] == {"id": product.supplier.pk, "name": product.supplier.name}
    assert chosen.json()["supplier"] == {"id": other.pk, "name": "Comptoir du Fleuve"}


def test_supplier_forbidden_for_out(manager_client: APIClient, manager_user: User) -> None:
    product = stocked(10, manager_user)

    errors = _errors(
        _post(
            manager_client,
            product=product.pk,
            movement_type="OUT",
            quantity=1,
            reason="SALE",
            supplier=product.supplier.pk,
        )
    )

    assert errors == {"supplier": ["Le fournisseur ne s'applique qu'à une entrée."]}


def test_out_requires_reason(manager_client: APIClient, manager_user: User) -> None:
    product = stocked(10, manager_user)

    errors = _errors(_post(manager_client, product=product.pk, movement_type="OUT", quantity=1))

    assert errors == {"reason": ["Choisissez le motif de la sortie."]}


def test_reason_forbidden_for_in(manager_client: APIClient) -> None:
    errors = _errors(
        _post(
            manager_client,
            product=ProductFactory().pk,
            movement_type="IN",
            quantity=1,
            reason="LOSS",
        )
    )

    assert errors == {"reason": ["Le motif ne s'applique qu'à une sortie."]}


@pytest.mark.parametrize(("kind", "quantity"), [("IN", 0), ("OUT", -3), ("IN", -1)])
def test_quantity_at_least_one_for_in_and_out(
    manager_client: APIClient, kind: str, quantity: int
) -> None:
    body: dict[str, Any] = {"reason": "SALE"} if kind == "OUT" else {}

    errors = _errors(
        _post(
            manager_client,
            product=ProductFactory().pk,
            movement_type=kind,
            quantity=quantity,
            **body,
        )
    )

    assert errors["quantity"] == ["La quantité doit être au moins 1."]


@pytest.mark.parametrize(
    ("kind", "quantity"),
    [("IN", 1_000_001), ("OUT", 1_000_001), ("ADJUSTMENT", -1_000_001), ("ADJUSTMENT", 1_000_001)],
)
def test_quantity_is_capped_at_one_million(
    manager_client: APIClient, manager_user: User, kind: str, quantity: int
) -> None:
    product = stocked(10, manager_user)
    extra: dict[str, Any] = {"OUT": {"reason": "SALE"}, "ADJUSTMENT": {"comment": "Inventaire"}}

    errors = _errors(
        _post(
            manager_client,
            product=product.pk,
            movement_type=kind,
            quantity=quantity,
            **extra.get(kind, {}),
        )
    )

    assert errors == {"quantity": ["La quantité ne peut pas dépasser 1 000 000."]}
    assert StockMovement.objects.filter(product=product).count() == 1


def test_one_million_is_accepted(manager_client: APIClient) -> None:
    response = _post(
        manager_client, product=ProductFactory().pk, movement_type="IN", quantity=1_000_000
    )

    assert response.status_code == 201, response.content
    assert response.json()["quantity_after"] == 1_000_000


def test_adjustment_requires_comment(manager_client: APIClient, manager_user: User) -> None:
    product = stocked(10, manager_user)

    blank = _post(
        manager_client, product=product.pk, movement_type="ADJUSTMENT", quantity=-2, comment="  "
    )
    zero = _post(
        manager_client,
        product=product.pk,
        movement_type="ADJUSTMENT",
        quantity=0,
        comment="Inventaire",
    )

    assert _errors(blank) == {"comment": ["Expliquez la raison de l'ajustement."]}
    assert _errors(zero) == {"quantity": ["Un ajustement doit modifier le stock (différent de 0)."]}


def test_manager_can_record_adjustment(manager_client: APIClient, manager_user: User) -> None:
    product = stocked(10, manager_user)

    response = _post(
        manager_client,
        product=product.pk,
        movement_type="ADJUSTMENT",
        quantity=-2,
        comment="Inventaire du 23/12 : 2 sachets déchirés",
    )

    assert response.status_code == 201, response.content
    assert (response.json()["quantity"], response.json()["quantity_after"]) == (-2, 8)


def test_out_larger_than_stock_409(manager_client: APIClient, manager_user: User) -> None:
    product = stocked(42, manager_user)

    response = _post(
        manager_client, product=product.pk, movement_type="OUT", quantity=50, reason="SALE"
    )

    assert response.status_code == 409
    assert response.json() == {
        "type": "conflict",
        "detail": "Stock insuffisant : 42 unités disponibles, 50 demandées.",
        "errors": {"quantity": ["Stock insuffisant : 42 unités disponibles, 50 demandées."]},
    }
    assert StockMovement.objects.filter(product=product).count() == 1


def test_archived_product_409(manager_client: APIClient) -> None:
    product = ProductFactory(is_active=False)

    response = _post(manager_client, product=product.pk, movement_type="IN", quantity=3)

    assert response.status_code == 409
    assert "archivé" in response.json()["detail"]


def test_unknown_product_400(manager_client: APIClient) -> None:
    errors = _errors(_post(manager_client, product=999_999, movement_type="IN", quantity=3))

    assert errors == {"product": ["Ce produit n'existe pas."]}


def test_occurred_at_future_400(manager_client: APIClient) -> None:
    later = timezone.now() + timedelta(minutes=10)

    errors = _errors(
        _post(
            manager_client,
            product=ProductFactory().pk,
            movement_type="IN",
            quantity=1,
            occurred_at=later.isoformat(),
        )
    )

    assert errors == {"occurred_at": ["La date ne peut pas être dans le futur."]}


def test_occurred_at_within_tolerance_and_window_accepted(manager_client: APIClient) -> None:
    product = ProductFactory()
    for moment in (
        timezone.now() + timedelta(minutes=4),
        timezone.now() - timedelta(days=6, hours=23),
    ):
        response = _post(
            manager_client,
            product=product.pk,
            movement_type="IN",
            quantity=1,
            occurred_at=moment.isoformat(),
        )
        assert response.status_code == 201, response.content


def test_occurred_at_too_old_400(manager_client: APIClient) -> None:
    errors = _errors(
        _post(
            manager_client,
            product=ProductFactory().pk,
            movement_type="IN",
            quantity=1,
            occurred_at=(timezone.now() - timedelta(days=7, minutes=1)).isoformat(),
        )
    )

    assert errors == {"occurred_at": ["La date ne peut pas remonter à plus de 7 jours."]}


def test_created_by_is_request_user_and_not_writable(
    manager_client: APIClient, manager_user: User
) -> None:
    someone_else = UserFactory(role=Role.ADMIN)

    response = _post(
        manager_client,
        product=ProductFactory().pk,
        movement_type="IN",
        quantity=4,
        created_by=someone_else.pk,
        quantity_after=999,
    )

    assert response.status_code == 201
    assert response.json()["created_by"]["id"] == manager_user.pk
    assert response.json()["quantity_after"] == 4


def test_update_delete_405(admin_client: APIClient, admin_user: User) -> None:
    movement = receive(ProductFactory(), 5, admin_user)
    url = f"{URL}{movement.pk}/"

    for method in ("put", "patch", "delete"):
        response = getattr(admin_client, method)(url, {"quantity": 1}, format="json")
        assert response.status_code == 405
        assert response.json()["type"] == "method_not_allowed"
    assert StockMovement.objects.get(pk=movement.pk).quantity == 5


# ─── List ─────────────────────────────────────────────────────────────


def test_list_all_users_movements_with_filters(
    manager_client: APIClient, manager_user: User, admin_user: User
) -> None:
    rice = stocked(50, admin_user, name="Riz parfumé 5 kg")
    oil = stocked(30, manager_user, name="Huile végétale 1 L")
    sell(rice, 5, manager_user)
    record = sell(oil, 2, admin_user, reason="LOSS")
    adjust(oil, -1, manager_user, comment="Bidon percé")

    everything = manager_client.get(URL).json()
    assert everything["count"] == 5  # movements of every user, not only mine
    by_type = manager_client.get(URL, {"movement_type": "OUT"}).json()
    assert {m["reason"] for m in by_type["results"]} == {"SALE", "LOSS"}
    by_reason = manager_client.get(URL, {"reason": "LOSS"}).json()
    assert [m["id"] for m in by_reason["results"]] == [record.pk]
    by_product = manager_client.get(URL, {"product": oil.pk}).json()
    assert by_product["count"] == 3
    by_user = manager_client.get(URL, {"created_by": manager_user.pk}).json()
    assert by_user["count"] == 3
    several = manager_client.get(URL, {"movement_type": "IN,ADJUSTMENT"}).json()
    assert several["count"] == 3
    searched = manager_client.get(URL, {"search": "percé"}).json()
    assert searched["count"] == 1
    assert manager_client.get(URL, {"search": "riz"}).json()["count"] == 2


def test_list_default_order_newest_first(manager_client: APIClient, manager_user: User) -> None:
    product = ProductFactory()
    old = receive(product, 5, manager_user, occurred_at=timezone.now() - timedelta(days=2))
    new = receive(product, 5, manager_user)

    ids = [m["id"] for m in manager_client.get(URL).json()["results"]]
    assert ids == [new.pk, old.pk]
    by_quantity = manager_client.get(URL, {"ordering": "-quantity"}).json()["results"]
    assert by_quantity[0]["quantity"] == 5


def test_list_query_count(manager_client: APIClient, manager_user: User) -> None:
    for _ in range(3):
        receive(ProductFactory(), 5, manager_user)
    manager_client.get(URL)

    with CaptureQueriesContext(connection) as few:
        manager_client.get(URL)
    for _ in range(10):
        receive(ProductFactory(supplier=SupplierFactory()), 5, UserFactory())
    with CaptureQueriesContext(connection) as many:
        response = manager_client.get(URL)

    assert response.json()["count"] == 13
    assert len(many) == len(few) <= 3


def test_date_range_inclusive(manager_client: APIClient, manager_user: User) -> None:
    product = ProductFactory()
    with time_machine.travel(datetime(2026, 12, 20, 12, 0, tzinfo=timezone.get_current_timezone())):
        first = receive(
            product, 1, manager_user, occurred_at=timezone.now() - timedelta(days=2)
        )  # 18th
        second = receive(
            product, 1, manager_user, occurred_at=timezone.now() - timedelta(days=1)
        )  # 19th
        receive(product, 1, manager_user)  # 20th

    response = manager_client.get(URL, {"date_from": "2026-12-18", "date_to": "2026-12-19"})

    assert sorted(m["id"] for m in response.json()["results"]) == [first.pk, second.pk]


def test_date_from_after_date_to_400(manager_client: APIClient) -> None:
    response = manager_client.get(URL, {"date_from": "2026-12-20", "date_to": "2026-12-01"})

    assert _errors(response) == {"date_to": ["La date de fin doit être après la date de début."]}


def test_retrieve(manager_client: APIClient, manager_user: User) -> None:
    movement = receive(ProductFactory(), 3, manager_user)

    assert manager_client.get(f"{URL}{movement.pk}/").json()["id"] == movement.pk
    assert manager_client.get(f"{URL}999999/").status_code == 404


# ─── Product sub-routes ───────────────────────────────────────────────


def test_product_movements(manager_client: APIClient, manager_user: User) -> None:
    product = stocked(20, manager_user)
    sell(product, 3, manager_user)
    receive(stocked(5, manager_user), 1, manager_user)  # another product

    response = manager_client.get(f"/api/v1/products/{product.pk}/movements/")
    only_out = manager_client.get(
        f"/api/v1/products/{product.pk}/movements/", {"movement_type": "OUT"}
    )

    assert response.status_code == 200
    assert response.json()["count"] == 2
    assert only_out.json()["count"] == 1
    assert manager_client.get("/api/v1/products/999999/movements/").status_code == 404


def test_stock_history_end_of_day_levels(manager_client: APIClient, manager_user: User) -> None:
    tz = timezone.get_current_timezone()
    with time_machine.travel(datetime(2026, 12, 10, 9, 0, tzinfo=tz)):
        product = ProductFactory(min_threshold=15)
    with time_machine.travel(datetime(2026, 12, 12, 10, 0, tzinfo=tz)):
        receive(product, 40, manager_user)
        sell(product, 5, manager_user)
    with time_machine.travel(datetime(2026, 12, 14, 16, 0, tzinfo=tz)):
        sell(product, 10, manager_user)
        # Entered on the 14th, happened on the 13th: it counts on the 13th.
        adjust(product, -2, manager_user)
        late = sell(product, 3, manager_user, occurred_at=timezone.now() - timedelta(days=1))
        assert late.quantity_after == 20

    with time_machine.travel(datetime(2026, 12, 15, 8, 0, tzinfo=tz)):
        body = manager_client.get(
            f"/api/v1/products/{product.pk}/stock-history/", {"days": 30}
        ).json()

    assert body["product_id"] == product.pk
    assert body["min_threshold"] == 15
    assert body["reorder_point"] is None
    assert body["points"] == [
        {"date": "2026-12-10", "quantity": 0},  # created that day: earlier days left out
        {"date": "2026-12-11", "quantity": 0},
        {"date": "2026-12-12", "quantity": 35},
        {"date": "2026-12-13", "quantity": 32},
        {"date": "2026-12-14", "quantity": 20},
        {"date": "2026-12-15", "quantity": 20},
    ]


def test_stock_history_days_window(manager_client: APIClient, manager_user: User) -> None:
    product = stocked(10, manager_user)
    Product.objects.filter(pk=product.pk).update(created_at=timezone.now() - timedelta(days=400))
    url = f"/api/v1/products/{product.pk}/stock-history/"

    assert len(manager_client.get(url).json()["points"]) == 180
    assert len(manager_client.get(url, {"days": 7}).json()["points"]) == 7
    assert _errors(manager_client.get(url, {"days": 731})) == {"days": ["Au plus 730 jours."]}
    assert manager_client.get("/api/v1/products/999999/stock-history/").status_code == 404


def test_authors_lists_users_who_recorded_movements(
    manager_client: APIClient, manager_user: User, admin_user: User
) -> None:
    UserFactory()  # never recorded anything
    product = ProductFactory()
    receive(product, 5, admin_user)
    receive(product, 5, admin_user)
    sell(product, 1, manager_user)

    response = manager_client.get(f"{URL}authors/")

    assert response.status_code == 200
    assert sorted(user["id"] for user in response.json()) == sorted(
        [manager_user.pk, admin_user.pk]
    )
    assert set(response.json()[0]) == {"id", "full_name"}
