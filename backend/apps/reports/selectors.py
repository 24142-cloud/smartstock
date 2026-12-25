"""Report builders (cahier §5.8): the database → a plain ``Report``, no rendering.

- ``stock_state``: every active product with its quantity, value and status, now.
- ``product_performance``: demand, average stock, turnover, days of cover and stock-out
  days per product over a period.
- ``movements``: the history of a period, with totals by type and by reason.

Values are at today's unit prices (no price history is kept), like the dashboard.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from django.db.models import Count, DecimalField, F, Q, QuerySet, Sum
from django.db.models.functions import TruncDay, TruncMonth, TruncWeek
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Category, Product, StockStatus, Supplier, stock_status_of
from apps.catalog.selectors import STOCK_STATUS_Q, latest_class, product_list
from apps.core import formatting as fr
from apps.core.models import SystemSettings
from apps.inventory.models import MovementType, OutReason, StockMovement
from apps.inventory.selectors import movement_list
from apps.inventory.services import DELTA
from apps.reports.data import Chart, Column, Filter, Kind, Report, Series, Table, Total

#: Rows sent in the JSON preview; the PDF and Excel files hold every row.
PREVIEW_ROWS = 200
#: Rows a file may hold: a 5 000-row PDF is about 120 pages.
MAX_ROWS = {"pdf": 5_000, "xlsx": 100_000}
DEMAND_REASONS = (OutReason.SALE, OutReason.INTERNAL_USE)
ZERO = Decimal("0.00")
MONEY = DecimalField(max_digits=None, decimal_places=2)
MONTHS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.",
          "nov.", "déc."]  # fmt: skip

STATUS_CHOICES = {status.value: str(status.label) for status in StockStatus}
TYPE_CHOICES = {kind.value: str(kind.label) for kind in MovementType}
REASON_CHOICES = {reason.value: str(reason.label) for reason in OutReason}


class TooManyRowsError(Exception):
    """The file would hold more rows than ``MAX_ROWS`` allows."""

    def __init__(self, count: int, limit: int) -> None:
        super().__init__(f"{count} > {limit}")
        self.count = count
        self.limit = limit


CHART_BARS = 10


def _category_chart(categories_rows: list[dict[str, Any]]) -> Chart:
    """Stock value per category; beyond ten categories, the ten that weigh most."""
    ranked = sorted(categories_rows, key=lambda group: group["value"], reverse=True)
    title = "Valeur du stock par catégorie"
    if len(ranked) > CHART_BARS:
        title = f"Les {CHART_BARS} catégories de plus forte valeur"
    top = ranked[:CHART_BARS]
    return Chart(
        title,
        "hbars",
        [group["category"] for group in top],
        [Series("Valeur", [float(group["value"]) for group in top])],
        "MRU",
    )


def _check_size(queryset: QuerySet[Any], max_rows: int | None) -> int:
    """The number of rows; ``TooManyRowsError`` before anything is loaded if too many."""
    count = queryset.count()
    if max_rows is not None and count > max_rows:
        raise TooManyRowsError(count, max_rows)
    return count


def _start_of(day: date) -> datetime:
    return timezone.make_aware(datetime.combine(day, time.min))


def _header(slug: str, title: str, description: str) -> dict[str, Any]:
    settings = SystemSettings.load()
    return {
        "slug": slug,
        "title": title,
        "description": description,
        "company_name": settings.company_name,
        "currency": settings.currency,
        "generated_at": timezone.now(),
    }


def _names(objects: Iterable[Any], many: str) -> str:
    """« Boissons, Hygiène » — or « 5 catégories » past three."""
    names = [str(item) for item in objects]
    return ", ".join(names) if len(names) <= 3 else f"{len(names)} {many}"


def _share(part: Decimal | int, whole: Decimal | int) -> Decimal | None:
    return (Decimal(part) / Decimal(whole)).quantize(Decimal("0.0001")) if whole else None


# ─── Time buckets of the charts ───────────────────────────────────────


@dataclass(frozen=True)
class Buckets:
    granularity: str  # day | week | month
    starts: list[date]

    @property
    def unit_label(self) -> str:
        return {"day": "par jour", "week": "par semaine", "month": "par mois"}[self.granularity]

    def label(self, start: date) -> str:
        if self.granularity == "day":
            return start.strftime("%d/%m")
        if self.granularity == "week":
            return start.strftime("%d/%m")
        return f"{MONTHS[start.month - 1]} {start:%y}"

    def of(self, day: date) -> date:
        if self.granularity == "week":
            return day - timedelta(days=day.weekday())
        if self.granularity == "month":
            return day.replace(day=1)
        return day


def buckets(date_from: date, date_to: date) -> Buckets:
    """Days up to 31 days, weeks (from Monday) up to 26 weeks, months beyond."""
    days = (date_to - date_from).days + 1
    granularity = "day" if days <= 31 else "week" if days <= 182 else "month"
    probe = Buckets(granularity, [])
    starts: list[date] = []
    current = probe.of(date_from)
    while current <= date_to:
        starts.append(current)
        if granularity == "day":
            current += timedelta(days=1)
        elif granularity == "week":
            current += timedelta(days=7)
        else:
            current = (current.replace(day=28) + timedelta(days=4)).replace(day=1)
    return Buckets(granularity, starts)


TRUNC = {"day": TruncDay, "week": TruncWeek, "month": TruncMonth}


# ─── État du stock ────────────────────────────────────────────────────

STOCK_COLUMNS = [
    Column("reference", "Référence", Kind.CODE, weight=1.1),
    Column("name", "Produit", weight=3.0),
    Column("category", "Catégorie", weight=1.5),
    Column("supplier", "Fournisseur", weight=2.0),
    Column("quantity", "Quantité", Kind.INT),
    Column("min_threshold", "Seuil", Kind.INT, weight=0.8),
    Column("unit_price", "Prix unitaire", Kind.MONEY, weight=1.2),
    Column("value", "Valeur", Kind.MONEY, weight=1.4),
    Column("status", "État", Kind.CHOICE, choices=STATUS_CHOICES, weight=1.1),
]


def stock_state(
    *,
    categories: list[Category] | None = None,
    suppliers: list[Supplier] | None = None,
    statuses: list[str] | None = None,
    max_rows: int | None = None,
) -> Report:
    """Every active product: quantity, threshold, price, value and status, now."""
    products = product_list().filter(is_active=True)
    filters: list[Filter] = []
    if categories:
        products = products.filter(category__in=categories)
        filters.append(Filter("Catégories", _names(categories, "catégories")))
    if suppliers:
        products = products.filter(supplier__in=suppliers)
        filters.append(Filter("Fournisseurs", _names(suppliers, "fournisseurs")))
    if statuses:
        condition = Q()
        for status in statuses:
            condition |= STOCK_STATUS_Q[status]
        products = products.filter(condition)
        filters.append(Filter("États", ", ".join(STATUS_CHOICES[status] for status in statuses)))

    _check_size(products, max_rows)
    rows: list[dict[str, Any]] = []
    ordered = sorted(
        products, key=lambda p: (fr.sort_key(p.category.name), fr.sort_key(p.name), p.pk)
    )
    for product in ordered:
        rows.append(
            {
                "reference": product.reference,
                "name": product.name,
                "category": product.category.name,
                "supplier": product.supplier.name if product.supplier else None,
                "quantity": product.quantity,
                "min_threshold": product.min_threshold,
                "unit_price": product.unit_price,
                "value": product.stock_value,  # pyright: ignore[reportAttributeAccessIssue]
                "status": stock_status_of(product.quantity, product.min_threshold).value,
            }
        )

    value = sum((row["value"] for row in rows), ZERO)
    by_category: dict[str, dict[str, Any]] = {}
    for row in rows:
        group = by_category.setdefault(
            row["category"],
            {"category": row["category"], "products": 0, "value": ZERO, "out": 0, "low": 0},
        )
        group["products"] += 1
        group["value"] += row["value"]
        group["out"] += row["status"] == StockStatus.OUT
        group["low"] += row["status"] == StockStatus.LOW
    categories_rows = sorted(
        by_category.values(), key=lambda group: (-group["value"], fr.sort_key(group["category"]))
    )
    for group in categories_rows:
        group["share"] = _share(group["value"], value)

    return Report(
        **_header(
            "etat-du-stock",
            "État du stock",
            "Quantité, valeur et état de chaque produit actif, à l'instant de la génération.",
        ),
        period=None,
        filters=filters,
        totals=[
            Total("products", "Produits", len(rows)),
            Total("stock_value", "Valeur du stock", value, Kind.MONEY),
            Total("out_of_stock", "En rupture", sum(r["status"] == StockStatus.OUT for r in rows)),
            Total("low_stock", "Stock faible", sum(r["status"] == StockStatus.LOW for r in rows)),
        ],
        table=Table(
            "products",
            "Produits",
            STOCK_COLUMNS,
            rows,
            empty="Aucun produit actif pour ces filtres.",
        ),
        sections=[
            Table(
                "categories",
                "Par catégorie",
                [
                    Column("category", "Catégorie", weight=2.0),
                    Column("products", "Produits", Kind.INT),
                    Column("value", "Valeur", Kind.MONEY, weight=1.4),
                    Column("share", "Part de la valeur", Kind.PERCENT),
                    Column("out", "En rupture", Kind.INT),
                    Column("low", "Stock faible", Kind.INT),
                ],
                categories_rows,
            )
        ],
        charts=[_category_chart(categories_rows)] if rows else [],
        notes=[
            "Valeur = quantité × prix unitaire actuel.",
            "Stock faible : quantité au plus égale au seuil minimal. Rupture : quantité nulle.",
        ],
    )


# ─── Performance des produits ─────────────────────────────────────────

PERFORMANCE_COLUMNS = [
    Column("reference", "Référence", Kind.CODE, weight=1.1),
    Column("name", "Produit", weight=3.0),
    Column("category", "Catégorie", weight=1.5),
    Column("demand_qty", "Demande (unités)", Kind.INT, weight=1.1),
    Column("demand_value", "Demande (valeur)", Kind.MONEY, weight=1.4),
    Column("average_stock", "Stock moyen", Kind.DECIMAL),
    Column("turnover", "Rotation", Kind.DECIMAL, weight=0.9),
    Column("quantity", "Stock actuel", Kind.INT),
    Column("cover_days", "Couverture (jours)", Kind.INT, weight=1.1),
    Column("stockout_days", "Jours de rupture", Kind.INT, weight=1.1),
    Column("abc_xyz", "Classe", Kind.CODE, weight=0.8),
    Column("forecast_accuracy", "Précision prévision", Kind.PERCENT, weight=1.1),
]


@dataclass
class _Walk:
    """One product over the period, replayed day by day from its movements."""

    days: int = 0
    stock_sum: int = 0
    stockout_days: int = 0
    demand: int = 0


def _walk(
    product: Product,
    moves: list[tuple[date, int, int]],
    date_from: date,
    date_to: date,
) -> _Walk:
    """``moves`` = (local day, delta, demand quantity) from ``date_from`` until now.

    The stock at the start of the period is the current quantity minus every delta since
    then; each day of the period counts from the day the product was created. A day is
    a stock-out day when the stock was nil at some point of it.
    """
    level = product.quantity - sum(delta for _, delta, _ in moves)
    first_day = max(date_from, fr.local(product.created_at).date())
    walk = _Walk()
    index, count = 0, len(moves)
    current = date_from
    while current <= date_to:
        nil = level <= 0
        while index < count and moves[index][0] == current:
            _, delta, demand = moves[index]
            level += delta
            nil = nil or level <= 0
            walk.demand += demand
            index += 1
        if current >= first_day:
            walk.days += 1
            walk.stock_sum += level
            walk.stockout_days += nil
        current += timedelta(days=1)
    return walk


def product_performance(
    *,
    date_from: date,
    date_to: date,
    categories: list[Category] | None = None,
    suppliers: list[Supplier] | None = None,
    abc_classes: list[str] | None = None,
    max_rows: int | None = None,
) -> Report:
    """Demand, average stock, turnover, days of cover, stock-out days and the ABC/XYZ
    classes of the latest classification per product."""
    products_qs = (
        Product.objects.select_related("category")
        .filter(is_active=True)
        .annotate(abc_class=latest_class("abc_class"), xyz_class=latest_class("xyz_class"))
    )
    filters: list[Filter] = []
    if abc_classes:
        products_qs = products_qs.filter(abc_class__in=abc_classes)
        filters.append(Filter("Classes ABC", ", ".join(sorted(abc_classes))))
    if categories:
        products_qs = products_qs.filter(category__in=categories)
        filters.append(Filter("Catégories", _names(categories, "catégories")))
    if suppliers:
        products_qs = products_qs.filter(supplier__in=suppliers)
        filters.append(Filter("Fournisseurs", _names(suppliers, "fournisseurs")))
    _check_size(products_qs, max_rows)
    products = sorted(products_qs, key=lambda product: (fr.sort_key(product.name), product.pk))

    start, end = _start_of(date_from), _start_of(date_to + timedelta(days=1))
    moves: dict[int, list[tuple[date, int, int]]] = defaultdict(list)
    window = buckets(date_from, date_to)
    weekly: dict[date, Decimal] = defaultdict(lambda: ZERO)
    prices = {product.pk: product.unit_price for product in products}
    history = (
        StockMovement.objects.filter(product__in=products, occurred_at__gte=start)
        .annotate(delta=DELTA)
        .order_by("occurred_at", "id")
        .values_list("product_id", "occurred_at", "delta", "movement_type", "reason", "quantity")
    )
    for product_id, occurred_at, delta, kind, reason, quantity in history.iterator(2_000):
        day = fr.local(occurred_at).date()
        is_demand = kind == MovementType.OUT and reason in DEMAND_REASONS and occurred_at < end
        moves[product_id].append((day, delta, quantity if is_demand else 0))
        if is_demand:
            weekly[window.of(day)] += quantity * prices[product_id]

    from apps.analytics.selectors import realized_in_period

    accuracies = realized_in_period([product.pk for product in products], date_from, date_to)
    rows: list[dict[str, Any]] = []
    for product in products:
        walk = _walk(product, moves[product.pk], date_from, date_to)
        average = Decimal(walk.stock_sum) / walk.days if walk.days else None
        daily_demand = Decimal(walk.demand) / walk.days if walk.days else ZERO
        rows.append(
            {
                "reference": product.reference,
                "name": product.name,
                "category": product.category.name,
                "demand_qty": walk.demand,
                "demand_value": (walk.demand * product.unit_price).quantize(ZERO),
                "average_stock": average.quantize(Decimal("0.1")) if average is not None else None,
                "turnover": (Decimal(walk.demand) / average).quantize(Decimal("0.1"))
                if average
                else None,
                "quantity": product.quantity,
                "cover_days": int(product.quantity / daily_demand) if daily_demand else None,
                "stockout_days": walk.stockout_days,
                "abc_xyz": f"{product.abc_class}{product.xyz_class}"  # pyright: ignore[reportAttributeAccessIssue]
                if product.abc_class  # pyright: ignore[reportAttributeAccessIssue]
                else None,
                "forecast_accuracy": accuracies.get(product.pk),
            }
        )
    rows.sort(key=lambda row: (-row["demand_value"], fr.sort_key(row["name"])))

    demand_value = sum((row["demand_value"] for row in rows), ZERO)
    by_category: dict[str, dict[str, Any]] = {}
    for row in rows:
        group = by_category.setdefault(
            row["category"],
            {"category": row["category"], "products": 0, "demand_qty": 0, "demand_value": ZERO},
        )
        group["products"] += 1
        group["demand_qty"] += row["demand_qty"]
        group["demand_value"] += row["demand_value"]
    categories_rows = sorted(
        by_category.values(),
        key=lambda group: (-group["demand_value"], fr.sort_key(group["category"])),
    )
    for group in categories_rows:
        group["share"] = _share(group["demand_value"], demand_value)

    top = [row for row in rows if row["demand_value"] > 0][:CHART_BARS]
    charts = []
    if demand_value:
        charts = [
            Chart(
                f"Demande {window.unit_label} (valeur)",
                "bars",
                [window.label(start) for start in window.starts],
                [Series("Demande", [float(weekly[start]) for start in window.starts])],
                "MRU",
            ),
            Chart(
                "Les 10 produits les plus demandés (valeur)",
                "hbars",
                [row["name"] for row in top],
                [Series("Demande", [float(row["demand_value"]) for row in top])],
                "MRU",
            ),
        ]

    return Report(
        **_header(
            "performance-des-produits",
            "Performance des produits",
            "Demande, rotation, couverture, jours de rupture, classe ABC/XYZ et précision des "
            "prévisions de chaque produit actif sur la période.",
        ),
        period=(date_from, date_to),
        filters=filters,
        totals=[
            Total("products", "Produits", len(rows)),
            Total("demand_qty", "Demande (unités)", sum(row["demand_qty"] for row in rows)),
            Total("demand_value", "Demande (valeur)", demand_value, Kind.MONEY),
            Total(
                "products_with_stockouts",
                "Produits en rupture au moins un jour",
                sum(row["stockout_days"] > 0 for row in rows),
            ),
            Total(
                "products_without_demand",
                "Produits sans demande",
                sum(row["demand_qty"] == 0 for row in rows),
            ),
        ],
        table=Table(
            "products",
            "Produits",
            PERFORMANCE_COLUMNS,
            rows,
            empty="Aucun produit actif pour ces filtres.",
        ),
        sections=[
            Table(
                "categories",
                "Par catégorie",
                [
                    Column("category", "Catégorie", weight=2.0),
                    Column("products", "Produits", Kind.INT),
                    Column("demand_qty", "Demande (unités)", Kind.INT),
                    Column("demand_value", "Demande (valeur)", Kind.MONEY, weight=1.4),
                    Column("share", "Part de la demande", Kind.PERCENT),
                ],
                categories_rows,
            )
        ],
        charts=charts,
        notes=[
            "Demande : sorties pour vente et usage interne (pertes et retours exclus), "
            "valorisées au prix unitaire actuel.",
            "Stock moyen : moyenne des stocks de fin de journée. Rotation : demande ÷ stock moyen.",
            "Couverture : stock actuel ÷ demande moyenne par jour de la période.",
            "Jours de rupture : jours où le stock a été nul à un moment de la journée.",
            "Classe : classification ABC/XYZ la plus récente (A = forte valeur consommée, "
            "X = demande régulière) ; vide pour un produit pas encore classé.",
            "Précision prévision : 1 − WAPE (Σ |prévu − réel| ÷ Σ réel) des prévisions des "
            "semaines de la période déjà écoulées, la plus récente pour chaque semaine ; vide "
            "sans prévision passée.",
        ],
    )


# ─── Historique des mouvements ────────────────────────────────────────

MOVEMENT_COLUMNS = [
    Column("occurred_at", "Date", Kind.DATETIME, weight=1.75),
    Column("movement_type", "Type", Kind.CHOICE, choices=TYPE_CHOICES, weight=1.05),
    Column("reason", "Motif", Kind.CHOICE, choices=REASON_CHOICES, weight=1.0),
    Column("reference", "Référence", Kind.CODE, weight=1.1),
    Column("product", "Produit", weight=3.05),
    Column("quantity", "Quantité", Kind.SIGNED_INT, weight=0.95),
    Column("quantity_after", "Stock après", Kind.INT, weight=0.85),
    Column("source", "Fournisseur / commande", weight=1.8),
    Column("created_by", "Saisi par", weight=1.6),
    Column("comment", "Commentaire", weight=1.3),
]


def _movement_row(movement: StockMovement) -> dict[str, Any]:
    line = movement.purchase_order_line
    source = movement.supplier.name if movement.supplier else ""
    if line is not None:
        source = f"{source} — {line.order.number}" if source else line.order.number
    author = movement.created_by
    return {
        "occurred_at": movement.occurred_at,
        "movement_type": movement.movement_type,
        "reason": movement.reason or None,
        "reference": movement.product.reference,
        "product": movement.product.name,
        "quantity": -movement.quantity
        if movement.movement_type == MovementType.OUT
        else movement.quantity,
        "quantity_after": movement.quantity_after,
        "source": source or None,
        "created_by": author.get_full_name() if author else None,
        "comment": movement.comment or None,
    }


def movements(
    *,
    date_from: date,
    date_to: date,
    types: list[str] | None = None,
    reasons: list[str] | None = None,
    products: list[Product] | None = None,
    categories: list[Category] | None = None,
    authors: list[User] | None = None,
    limit: int | None = None,
    max_rows: int | None = None,
) -> Report:
    """The movements of a period in date order, with totals by type and by reason.

    ``limit`` keeps the first rows only (JSON preview); ``max_rows`` refuses a file that
    would be longer (``TooManyRowsError``) before loading anything.
    """
    start, end = _start_of(date_from), _start_of(date_to + timedelta(days=1))
    queryset: QuerySet[StockMovement] = movement_list().filter(
        occurred_at__gte=start, occurred_at__lt=end
    )
    filters: list[Filter] = []
    if types:
        queryset = queryset.filter(movement_type__in=types)
        filters.append(Filter("Types", ", ".join(TYPE_CHOICES[kind] for kind in types)))
    if reasons:
        queryset = queryset.filter(reason__in=reasons)
        filters.append(Filter("Motifs", ", ".join(REASON_CHOICES[reason] for reason in reasons)))
    if products:
        queryset = queryset.filter(product__in=products)
        filters.append(Filter("Produits", _names(products, "produits")))
    if categories:
        queryset = queryset.filter(product__category__in=categories)
        filters.append(Filter("Catégories", _names(categories, "catégories")))
    if authors:
        queryset = queryset.filter(created_by__in=authors)
        filters.append(
            Filter("Saisi par", ", ".join(author.get_full_name() for author in authors))
            if len(authors) <= 3
            else Filter("Saisi par", f"{len(authors)} utilisateurs")
        )

    count = _check_size(queryset, max_rows)

    value = Sum(F("quantity") * F("product__unit_price"), output_field=MONEY)
    by_type = {
        group["movement_type"]: group
        for group in queryset.order_by()
        .values("movement_type")
        .annotate(movements=Count("id"), units=Sum("quantity"), value=value)
    }
    by_reason = {
        group["reason"]: group
        for group in queryset.filter(movement_type=MovementType.OUT)
        .order_by()
        .values("reason")
        .annotate(movements=Count("id"), units=Sum("quantity"), value=value)
    }
    exits = by_type.get(MovementType.OUT, {})
    exit_units = exits.get("units") or 0

    window = buckets(date_from, date_to)
    trunc = TRUNC[window.granularity]("occurred_at", tzinfo=timezone.get_current_timezone())
    flows: dict[tuple[date, str], int] = {
        (group["bucket"].date(), group["movement_type"]): group["units"]
        for group in queryset.filter(movement_type__in=[MovementType.IN, MovementType.OUT])
        .order_by()
        .annotate(bucket=trunc)
        .values("bucket", "movement_type")
        .annotate(units=Sum("quantity"))
    }

    ordered = queryset.order_by("occurred_at", "id")
    rows: Iterable[dict[str, Any]]
    if limit is not None:
        rows = [_movement_row(movement) for movement in ordered[:limit]]
    else:
        rows = _stream(ordered)

    return Report(
        **_header(
            "mouvements",
            "Historique des mouvements",
            "Entrées, sorties et ajustements de la période, avec les totaux par type et par motif.",
        ),
        period=(date_from, date_to),
        filters=filters,
        totals=[
            Total("movements", "Mouvements", count),
            Total(
                "in_units", "Entrées (unités)", by_type.get(MovementType.IN, {}).get("units") or 0
            ),
            Total("out_units", "Sorties (unités)", exit_units),
            Total(
                "adjustment_units",
                "Ajustements (écart net)",
                by_type.get(MovementType.ADJUSTMENT, {}).get("units") or 0,
                Kind.SIGNED_INT,
            ),
            Total("out_value", "Valeur des sorties", exits.get("value") or ZERO, Kind.MONEY),
        ],
        table=Table(
            "movements",
            "Mouvements",
            MOVEMENT_COLUMNS,
            rows,
            row_count=count,
            empty="Aucun mouvement sur la période pour ces filtres.",
        ),
        sections=[
            Table(
                "types",
                "Par type",
                [
                    Column("movement_type", "Type", Kind.CHOICE, choices=TYPE_CHOICES, weight=1.4),
                    Column("movements", "Mouvements", Kind.INT),
                    Column("units", "Unités", Kind.SIGNED_INT),
                    Column("value", "Valeur", Kind.MONEY, weight=1.4),
                ],
                [
                    {
                        "movement_type": kind.value,
                        "movements": by_type[kind]["movements"],
                        "units": (-1 if kind == MovementType.OUT else 1) * by_type[kind]["units"],
                        "value": (-1 if kind == MovementType.OUT else 1) * by_type[kind]["value"],
                    }
                    for kind in MovementType
                    if kind in by_type
                ],
            ),
            Table(
                "reasons",
                "Sorties par motif",
                [
                    Column("reason", "Motif", Kind.CHOICE, choices=REASON_CHOICES, weight=1.4),
                    Column("movements", "Mouvements", Kind.INT),
                    Column("units", "Unités", Kind.INT),
                    Column("value", "Valeur", Kind.MONEY, weight=1.4),
                    Column("share", "Part des sorties", Kind.PERCENT),
                ],
                [
                    {
                        "reason": reason.value,
                        "movements": by_reason[reason]["movements"],
                        "units": by_reason[reason]["units"],
                        "value": by_reason[reason]["value"],
                        "share": _share(by_reason[reason]["units"], exit_units),
                    }
                    for reason in OutReason
                    if reason in by_reason
                ],
            ),
        ],
        charts=[
            Chart(
                f"Entrées et sorties {window.unit_label} (unités)",
                "bars",
                [window.label(start) for start in window.starts],
                [
                    Series("Entrées", [flows.get((s, MovementType.IN), 0) for s in window.starts]),
                    Series("Sorties", [flows.get((s, MovementType.OUT), 0) for s in window.starts]),
                ],
                "unités",
            )
        ]
        if flows
        else [],
        notes=[
            "Quantités signées : + entrée, − sortie ; un ajustement porte son écart. "
            "Valeurs au prix unitaire actuel.",
        ],
    )


def _stream(queryset: QuerySet[StockMovement]) -> Iterator[dict[str, Any]]:
    """Rows read in chunks, so a long history never sits in memory at once."""
    for movement in queryset.iterator(chunk_size=2_000):
        yield _movement_row(movement)
