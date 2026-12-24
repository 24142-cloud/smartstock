"""Replay the demo company's history, day by day, into the database.

The simulation follows the business rules of ``inventory.services`` without calling them
for every row (tens of thousands of movements would take minutes): an exit never takes
more than the stock, alerts open and close exactly like ``evaluate_stock_alerts``, every
movement and order action has its audit entry, orders are placed when the stock position
reaches the threshold and received after the supplier's real, variable delay. Rows are
written with ``bulk_create`` in chunks, so memory stays flat whatever the period.

Anomalies are injected on purpose (``ANOMALY_RATES``) and listed in the ground-truth
CSV; they are never stored on a model.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any

from django.db import models
from django.db.models import Max, OuterRef, Subquery, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.accounts.models import User
from apps.catalog.models import Category, Product, Supplier
from apps.core.models import AuditAction, AuditLog, SystemSettings
from apps.core.services import jsonable
from apps.inventory.models import (
    Alert,
    AlertType,
    MovementType,
    OrderStatus,
    OutReason,
    PurchaseOrder,
    PurchaseOrderLine,
    StockMovement,
)
from apps.inventory.services import DELTA, stock_alert_message

from . import business
from .business import Loss, ProductData, Profile, SupplierData
from .calendar import holidays, season_factor

CHUNK = 5000

#: Injected anomalies: episodes per day for 60 products (scaled to the product count).
ANOMALY_RATES = {
    "LARGE_OUT": 0.30,
    "BURST": 0.07,
    "OFF_HOURS": 0.30,
    "LARGE_ADJUSTMENT": 0.12,
    "FREQUENT_ADJUSTMENTS": 0.03,
    "LOSS_SPIKE": 0.10,
    "SUDDEN_VARIATION": 0.05,
}
#: Weekend / holiday movements, per closed day (``OFF_HOURS`` too).
CLOSED_DAY_RATE = 0.25

MOVEMENT_LABELS = dict(MovementType.choices)

BREAKAGE_COMMENTS = (
    "Casse lors de la manutention.",
    "Carton endommagé au déchargement.",
    "Casse en rayon.",
)
EXPIRY_COMMENTS = ("Produit périmé retiré de la vente.", "Date limite de consommation dépassée.")
VAGUE_ADJUSTMENTS = ("Correction.", "Régularisation.", "Ajustement de stock.")


@dataclass(frozen=True)
class InjectedAnomaly:
    kind: str
    group: int
    description: str


@dataclass
class AnomalyRow:
    movement_id: int
    kind: str
    group: int
    product_reference: str
    occurred_at: datetime
    user_email: str
    quantity: int
    description: str


@dataclass
class ProductState:
    data: ProductData
    obj: Product
    supplier: SupplierState
    min_threshold: int
    stock: int = 0
    on_order: int = 0
    open_alert: Alert | None = None

    @property
    def position(self) -> int:
        return self.stock + self.on_order


@dataclass
class SupplierState:
    data: SupplierData
    obj: Supplier
    products: list[ProductState] = field(default_factory=list)


@dataclass
class LineState:
    obj: PurchaseOrderLine
    product: ProductState
    quantity: int
    received: int = 0


@dataclass
class OrderState:
    obj: PurchaseOrder
    supplier: SupplierState
    lines: list[LineState]
    creator: User


@dataclass
class Event:
    """Something that happens at ``at``: a movement, a reception or a cancellation."""

    at: datetime
    kind: str  # "movement", "reception", "cancel"
    user: User
    product: ProductState | None = None
    movement_type: str = ""
    quantity: int = 0  # units out for an exit, signed delta for an adjustment
    reason: str | None = None
    comment: str = ""
    exact: bool = False  # skipped (not shortened) when the stock is too low
    anomaly: InjectedAnomaly | None = None
    order: OrderState | None = None
    deliveries: list[tuple[LineState, int]] = field(default_factory=list)
    cancel_reason: str = ""


@dataclass
class Summary:
    categories: int = 0
    suppliers: int = 0
    products: int = 0
    users: int = 0
    movements: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    orders: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    alerts_open: int = 0
    alerts_total: int = 0
    audit_entries: int = 0
    lost_sales: int = 0
    anomalies: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    start: date | None = None
    end: date | None = None

    @property
    def movement_total(self) -> int:
        return sum(self.movements.values())

    @property
    def order_total(self) -> int:
        return sum(self.orders.values())


def months_before(day: date, months: int) -> date:
    """The same day ``months`` months earlier (clamped to the month's length)."""
    month_index = day.year * 12 + day.month - 1 - months
    year, month = divmod(month_index, 12)
    month += 1
    for candidate in (day.day, 30, 29, 28):
        try:
            return date(year, month, candidate)
        except ValueError:
            continue
    raise ValueError(day)


def poisson(rng: random.Random, lam: float) -> int:
    """A Poisson draw (normal approximation above 30)."""
    if lam <= 0:
        return 0
    if lam > 30:
        return max(0, round(rng.gauss(lam, math.sqrt(lam))))
    limit, k, product = math.exp(-lam), 0, 1.0
    while True:
        product *= rng.random()
        if product <= limit:
            return k
        k += 1


@contextmanager
def historical_timestamps() -> Iterator[None]:
    """Let the seed write past ``created_at`` / ``updated_at`` values: ``auto_now`` and
    ``auto_now_add`` would replace them with the current time."""
    fields: list[models.DateTimeField] = []
    for model in (Category, Supplier, Product, AuditLog, PurchaseOrder, SystemSettings):
        for model_field in model._meta.concrete_fields:
            if isinstance(model_field, models.DateTimeField) and (
                model_field.auto_now or model_field.auto_now_add
            ):
                fields.append(model_field)
    saved = [(f, f.auto_now, f.auto_now_add) for f in fields]
    for model_field in fields:
        model_field.auto_now = model_field.auto_now_add = False
    try:
        yield
    finally:
        for model_field, auto_now, auto_now_add in saved:
            model_field.auto_now, model_field.auto_now_add = auto_now, auto_now_add


class DemoHistory:
    """Builds the catalog and replays ``months`` months of activity ending now."""

    def __init__(
        self,
        *,
        seed: int,
        months: int,
        products: tuple[ProductData, ...],
        users: dict[str, User],
        now: datetime | None = None,
    ) -> None:
        # Reproducible demo data, not security: a seeded generator is what we want.
        self.rng = random.Random(seed)  # noqa: S311
        self.now = now or timezone.now()
        self.tz = timezone.get_current_timezone()
        self.today = timezone.localdate(self.now)
        self.start = months_before(self.today, months)
        self.product_data = products
        self.users = users
        self.admin = users["admin@smartstock.mr"]
        self.sellers = list(business.SALES_SHARE)
        self.seller_weights = [business.SALES_SHARE[email] for email in self.sellers]
        self.managers = [u for email, u in users.items() if email != "admin@smartstock.mr"]

        settings = SystemSettings.load()
        self.settings = settings
        self.working_days = set(settings.working_days)
        self.day_start = settings.working_hours_start
        self.day_end = settings.working_hours_end
        self._holidays: dict[int, set[date]] = {}

        self.summary = Summary(start=self.start, end=self.today)
        self.products: list[ProductState] = []
        self.suppliers: dict[str, SupplierState] = {}
        self.orders: list[OrderState] = []
        self.scheduled: dict[date, list[Event]] = defaultdict(list)
        self.order_numbers: dict[int, int] = defaultdict(int)
        self.movements: list[tuple[StockMovement, int, InjectedAnomaly | None]] = []
        self.audits: list[AuditLog] = []
        self.alerts: list[Alert] = []
        self.anomaly_rows: list[AnomalyRow] = []
        self.logged_in: set[tuple[date, int]] = set()
        self.groups = 0
        # Anomalies follow the sales volume: about 1.5 % of the movements.
        self.scale = sales_volume(products) / sales_volume(business.PRODUCTS)

    # ─── Calendar ─────────────────────────────────────────────────────

    def is_open(self, day: date) -> bool:
        if day.year not in self._holidays:
            self._holidays[day.year] = holidays(day.year)
        return day.isoweekday() in self.working_days and day not in self._holidays[day.year]

    def next_open(self, day: date) -> date:
        while not self.is_open(day):
            day += timedelta(days=1)
        return day

    def at(self, day: date, hour: float) -> datetime:
        """``day`` at ``hour`` (decimal hours, local time) with random seconds."""
        minutes = int(hour * 60)
        moment = datetime.combine(day, time(minutes // 60 % 24, minutes % 60), self.tz)
        return moment + timedelta(seconds=self.rng.randint(0, 59))

    def setup_time(self, days_before_start: int, hour: float) -> datetime:
        """A moment of the set-up days before the history (no random draw, so the
        sequence of the generator does not depend on what the set-up had to change)."""
        day = self.start - timedelta(days=days_before_start)
        minutes = int(hour * 60)
        return datetime.combine(day, time(minutes // 60, minutes % 60), self.tz)

    def working_time(self, day: date) -> datetime:
        start = self.day_start.hour + self.day_start.minute / 60 + 0.2
        end = self.day_end.hour + self.day_end.minute / 60 - 0.2
        return self.at(day, self.rng.uniform(start, end))

    def seller(self) -> User:
        return self.users[self.rng.choices(self.sellers, self.seller_weights)[0]]

    # ─── Catalog ──────────────────────────────────────────────────────

    def build_catalog(self) -> None:
        """Categories, suppliers and products, created by the admin before the history."""
        setup = self.setup_time(3, 9)
        clock = iter(setup + timedelta(seconds=40 * i) for i in range(10_000))
        used_categories = {p.category for p in self.product_data}
        used_suppliers = {p.supplier for p in self.product_data}

        categories: dict[str, Category] = {}
        for data in business.CATEGORIES:
            if data.key in used_categories:
                moment = next(clock)
                categories[data.key] = Category(
                    name=data.name,
                    description=data.description,
                    created_at=moment,
                    updated_at=moment,
                )
        Category.objects.bulk_create(categories.values())
        for category in categories.values():
            self.audit_create(
                category,
                category.created_at,
                {"name": category.name},
            )

        suppliers: dict[str, Supplier] = {}
        for data in business.SUPPLIERS:
            if data.key in used_suppliers:
                moment = next(clock)
                suppliers[data.key] = Supplier(
                    name=data.name,
                    contact_person=data.contact_person,
                    phone=data.phone,
                    email=data.email,
                    address=data.address,
                    lead_time_days=data.lead_time_days,
                    created_at=moment,
                    updated_at=moment,
                )
        Supplier.objects.bulk_create(suppliers.values())
        for key, supplier in suppliers.items():
            data = next(s for s in business.SUPPLIERS if s.key == key)
            self.suppliers[key] = SupplierState(data=data, obj=supplier)
            self.audit_create(
                supplier,
                supplier.created_at,
                {
                    "name": supplier.name,
                    "phone": supplier.phone,
                    "lead_time_days": supplier.lead_time_days,
                },
            )

        states: list[ProductState] = []
        for data in self.product_data:
            supplier = self.suppliers[data.supplier]
            threshold = initial_threshold(data, supplier.data)
            moment = next(clock)
            product = Product(
                name=data.name,
                reference=data.reference,
                description=data.description,
                category=categories[data.category],
                supplier=supplier.obj,
                unit_price=data.price,
                min_threshold=threshold,
                created_at=moment,
                updated_at=moment,
            )
            state = ProductState(data=data, obj=product, supplier=supplier, min_threshold=threshold)
            supplier.products.append(state)
            states.append(state)
        Product.objects.bulk_create([s.obj for s in states])
        for state in states:
            self.audit_create(
                state.obj,
                state.obj.created_at,
                {
                    "name": state.obj.name,
                    "reference": state.obj.reference,
                    "category": state.obj.category_id,  # pyright: ignore[reportAttributeAccessIssue]
                    "supplier": state.obj.supplier_id,  # pyright: ignore[reportAttributeAccessIssue]
                    "unit_price": jsonable(state.obj.unit_price),
                    "min_threshold": state.min_threshold,
                },
            )
        self.products = states
        self.summary.categories = len(categories)
        self.summary.suppliers = len(suppliers)
        self.summary.products = len(states)

    def audit_create(self, obj: models.Model, moment: datetime, data: dict[str, Any]) -> None:
        self.audit(
            self.admin,
            AuditAction.CREATE,
            obj,
            moment,
            {name: [None, value] for name, value in data.items()},
        )

    def audit(
        self,
        actor: User,
        action: AuditAction,
        target: models.Model,
        moment: datetime,
        changes: dict[str, Any],
        target_repr: str = "",
    ) -> None:
        self.audits.append(
            AuditLog(
                actor=actor,
                action=action,
                target_type=target._meta.label_lower,
                target_id=target.pk,
                target_repr=(target_repr or str(target))[:255],
                changes=changes,
                ip=self.ip(actor),
                created_at=moment,
            )
        )
        if len(self.audits) >= CHUNK:
            self.flush_audits()

    def ip(self, user: User) -> str:
        """Each workstation of the warehouse network has its own address."""
        return f"192.168.1.{20 + list(self.users.values()).index(user)}"

    # ─── Demand ───────────────────────────────────────────────────────

    def progress(self, day: date) -> float:
        span = max(1, (self.today - self.start).days)
        return (day - self.start).days / span

    def mean_demand(self, state: ProductState, day: date) -> float:
        data = state.data
        trend = 1 + (data.trend - 1) * self.progress(day)
        return data.base * season_factor(data.season, day) * trend

    def daily_demand(self, state: ProductState, day: date) -> int:
        mean = self.mean_demand(state, day)
        rng = self.rng
        match state.data.profile:
            case Profile.SMOOTH | Profile.TRENDING:
                return poisson(rng, mean)
            case Profile.ERRATIC:
                return poisson(rng, mean * rng.lognormvariate(-0.32, 0.8))
            case Profile.INTERMITTENT:
                if rng.random() >= 0.25:
                    return 0
                return max(1, round(rng.gauss(mean / 0.25, mean / 0.25 * 0.2)))
            case Profile.LUMPY:
                if rng.random() >= 0.15:
                    return 0
                return max(1, round(mean / 0.15 * rng.lognormvariate(-0.5, 1.0)))
            case Profile.DEAD:
                if self.progress(day) > 0.15 or rng.random() >= 0.3:
                    return 0
                return max(1, round(mean / 0.3))

    def ticket(self, state: ProductState) -> int:
        return 1 + poisson(self.rng, state.data.ticket - 1)

    def sales(self, day: date) -> list[Event]:
        events: list[Event] = []
        for state in self.products:
            remaining = self.daily_demand(state, day)
            while remaining > 0:
                quantity = min(remaining, self.ticket(state))
                remaining -= quantity
                events.append(
                    Event(
                        at=self.working_time(day),
                        kind="movement",
                        user=self.seller(),
                        product=state,
                        movement_type=MovementType.OUT,
                        quantity=quantity,
                        reason=OutReason.SALE,
                    )
                )
        return events

    def ordinary_outs(self, day: date) -> list[Event]:
        """Breakage, expiry and the warehouse's own use: real, small, not anomalies."""
        events: list[Event] = []
        rng = self.rng
        for state in self.products:
            data = state.data
            if data.loss == Loss.BREAKAGE and rng.random() < 0.02:
                comment = rng.choice(BREAKAGE_COMMENTS)
                quantity = 1 + poisson(rng, 0.5)
            elif data.loss == Loss.EXPIRY and rng.random() < 0.012:
                comment = rng.choice(EXPIRY_COMMENTS)
                quantity = 1 + poisson(rng, 1)
            else:
                comment = ""
                quantity = 0
            if quantity:
                events.append(self.out_event(day, state, quantity, OutReason.LOSS, comment))
            if data.internal and rng.random() < 0.05:
                comment = (
                    "Usage interne : bureau du dépôt."
                    if data.category == "BUR"
                    else "Usage interne : entretien de l'entrepôt."
                )
                events.append(
                    self.out_event(
                        day, state, 1 + poisson(rng, 0.3), OutReason.INTERNAL_USE, comment
                    )
                )
        return events

    def out_event(
        self, day: date, state: ProductState, quantity: int, reason: str, comment: str = ""
    ) -> Event:
        return Event(
            at=self.working_time(day),
            kind="movement",
            user=self.seller(),
            product=state,
            movement_type=MovementType.OUT,
            quantity=quantity,
            reason=reason,
            comment=comment,
        )

    def monthly_count(self, day: date) -> list[Event]:
        """Last working day of the month: the stock count finds a few small gaps."""
        following = day + timedelta(days=1)
        while not self.is_open(following):
            following += timedelta(days=1)
        if following.month == day.month:
            return []
        events: list[Event] = []
        counted = self.rng.sample(self.products, k=min(len(self.products), self.rng.randint(4, 6)))
        for state in counted:
            delta = self.rng.choice((-2, -1, -1, 1))
            events.append(
                Event(
                    at=self.at(day, self.rng.uniform(17.0, 17.7)),
                    kind="movement",
                    user=self.admin,
                    product=state,
                    movement_type=MovementType.ADJUSTMENT,
                    quantity=delta,
                    comment="Inventaire mensuel : écart de comptage.",
                    exact=True,
                )
            )
        return events

    # ─── Purchase orders ──────────────────────────────────────────────

    def place_orders(self, day: date) -> None:
        """Each morning the buyer orders from every supplier with a product at or below
        its threshold, adding that supplier's products that are close to it. Orders are
        numbered in the order they are placed during the morning."""
        orders: list[tuple[datetime, SupplierState, list[tuple[ProductState, int]]]] = []
        for supplier in self.suppliers.values():
            if not any(
                p.position <= self.reorder_level(p, day)
                for p in supplier.products
                if self.sells(p, day)
            ):
                continue
            lines: list[tuple[ProductState, int]] = []
            for state in supplier.products:
                level = self.reorder_level(state, day)
                if not self.sells(state, day) or state.position > level * 1.3:
                    continue
                cover = state.data.base * self.cover_factor(state, day) * 22
                wanted = max(level - state.position + cover, state.data.pack)
                quantity = math.ceil(wanted / state.data.pack) * state.data.pack
                lines.append((state, quantity))
            orders.append((self.at(day, self.rng.uniform(8.6, 10.5)), supplier, lines))
        for ordered_at, supplier, lines in sorted(orders, key=lambda order: order[0]):
            self.create_order(ordered_at, supplier, lines)

    def trend_seen(self, state: ProductState, day: date) -> float:
        return 1 + (state.data.trend - 1) * self.progress(day)

    def reorder_level(self, state: ProductState, day: date) -> float:
        """The buyer's trigger: the seuil minimal, raised while demand is high now or will
        be when the delivery arrives (they know Ramadan, Tabaski and the summer are
        coming), and with the trend they have seen so far."""
        lead = timedelta(days=state.supplier.data.lead_time_days)
        season = max(
            1.0,
            season_factor(state.data.season, day),
            0.85 * season_factor(state.data.season, day + lead),
        )
        return state.min_threshold * season * self.trend_seen(state, day)

    def cover_factor(self, state: ProductState, day: date) -> float:
        """Demand expected over the month after the delivery, compared with an ordinary
        day: an order placed at the end of Ramadan is sized for the weeks after it."""
        arrival = day + timedelta(days=state.supplier.data.lead_time_days)
        season = sum(
            season_factor(state.data.season, arrival + timedelta(days=offset))
            for offset in range(0, 30, 3)
        )
        return season / 10 * self.trend_seen(state, day)

    def sells(self, state: ProductState, day: date) -> bool:
        """Dead stock is no longer reordered once its sales have stopped."""
        return state.data.profile != Profile.DEAD or self.progress(day) <= 0.15

    def create_order(
        self, ordered_at: datetime, supplier: SupplierState, lines: list[tuple[ProductState, int]]
    ) -> None:
        rng = self.rng
        day = timezone.localdate(ordered_at)
        if ordered_at > self.now:
            return
        creator = self.admin if rng.random() < 0.6 else self.users["gestionnaire@smartstock.mr"]
        year = ordered_at.year
        self.order_numbers[year] += 1
        # The supplier promises a working day.
        expected = self.next_open(day + timedelta(days=supplier.data.lead_time_days))
        notes = rng.choice(business.ORDER_NOTES)
        order = PurchaseOrder.objects.create(
            number=f"CMD-{year}-{self.order_numbers[year]:04d}",
            supplier=supplier.obj,
            status=OrderStatus.PENDING,
            ordered_at=ordered_at,
            expected_at=expected,
            created_by=creator,
            notes=notes,
            created_at=ordered_at,
            updated_at=ordered_at,
        )
        line_objects = PurchaseOrderLine.objects.bulk_create(
            [
                PurchaseOrderLine(
                    order=order,
                    product=state.obj,
                    quantity=quantity,
                    unit_cost=state.obj.unit_price,
                )
                for state, quantity in lines
            ]
        )
        line_states = [
            LineState(obj=obj, product=state, quantity=quantity)
            for obj, (state, quantity) in zip(line_objects, lines, strict=True)
        ]
        for line in line_states:
            line.product.on_order += line.quantity
        state = OrderState(obj=order, supplier=supplier, lines=line_states, creator=creator)
        self.orders.append(state)
        self.login(creator, ordered_at)
        self.audit(
            creator,
            AuditAction.CREATE,
            order,
            ordered_at,
            {
                "number": [None, order.number],
                "supplier": [None, supplier.obj.pk],
                "expected_at": [None, jsonable(expected)],
                "notes": [None, notes],
                "lines": [
                    None,
                    [
                        {
                            "product": line.product.obj.pk,
                            "quantity": line.quantity,
                            "quantity_received": 0,
                            "unit_cost": jsonable(line.obj.unit_cost),
                        }
                        for line in line_states
                    ],
                ],
            },
        )
        self.plan_deliveries(day, state)

    def plan_deliveries(self, day: date, order: OrderState) -> None:
        """Real delay drawn from the supplier's mean and spread; sometimes late, partial
        or cancelled."""
        rng = self.rng
        data = order.supplier.data
        declared = data.lead_time_days
        if rng.random() < data.reliability:
            lead = max(1, round(declared * rng.uniform(0.7, 1.0)))
        else:  # late: by one day up to a few times the supplier's spread
            lead = declared + max(1, round(abs(rng.gauss(0, data.lead_std)) + 0.5))
        arrival = self.next_open(day + timedelta(days=lead))
        draw = rng.random()
        if draw < 0.015:
            cancel_day = self.next_open(day + timedelta(days=rng.randint(1, 3)))
            self.schedule_cancel(order, cancel_day, rng.choice(business.CANCEL_REASONS))
            return
        if draw < 0.14:
            short = rng.sample(order.lines, k=min(len(order.lines), rng.randint(1, 2)))
            first = [
                (
                    line,
                    math.ceil(line.quantity * rng.uniform(0.4, 0.8))
                    if line in short
                    else line.quantity,
                )
                for line in order.lines
            ]
            self.schedule_reception(order, arrival, first)
            if rng.random() < 0.75:
                later = self.next_open(arrival + timedelta(days=rng.randint(2, 7)))
                rest = [(line, line.quantity - quantity) for line, quantity in first]
                self.schedule_reception(order, later, [(ln, q) for ln, q in rest if q > 0])
            else:
                later = self.next_open(arrival + timedelta(days=rng.randint(5, 10)))
                self.schedule_cancel(order, later, business.PARTIAL_CANCEL_REASON)
            return
        self.schedule_reception(order, arrival, [(line, line.quantity) for line in order.lines])

    def schedule_reception(
        self, order: OrderState, day: date, deliveries: list[tuple[LineState, int]]
    ) -> None:
        receiver = self.rng.choice(self.managers)
        self.scheduled[day].append(
            Event(
                at=self.at(day, self.rng.uniform(10.0, 16.5)),
                kind="reception",
                user=receiver,
                order=order,
                deliveries=deliveries,
            )
        )

    def schedule_cancel(self, order: OrderState, day: date, reason: str) -> None:
        self.scheduled[day].append(
            Event(
                at=self.at(day, self.rng.uniform(11.0, 15.0)),
                kind="cancel",
                user=order.creator,
                order=order,
                cancel_reason=reason,
            )
        )

    # ─── Injected anomalies ───────────────────────────────────────────

    def anomaly_group(self, kind: str, description: str) -> InjectedAnomaly:
        self.groups += 1
        return InjectedAnomaly(kind=kind, group=self.groups, description=description)

    def pick_product(self, day: date, min_stock: int = 1) -> ProductState | None:
        candidates = [p for p in self.products if self.sells(p, day) and p.stock >= min_stock]
        if not candidates:
            return None
        return self.rng.choices(candidates, [p.data.base for p in candidates])[0]

    def anomalies(self, day: date, open_day: bool) -> list[Event]:
        rng = self.rng
        events: list[Event] = []
        if not open_day:
            if rng.random() < CLOSED_DAY_RATE * self.scale and (state := self.pick_product(day)):
                group = self.anomaly_group("OFF_HOURS", "Sortie un jour non ouvré.")
                event = self.out_event(day, state, self.ticket(state), OutReason.SALE)
                event.at = self.at(day, rng.uniform(9.0, 17.0))
                event.anomaly = group
                events.append(event)
            return events

        for kind, rate in ANOMALY_RATES.items():
            if rng.random() >= rate * self.scale:
                continue
            match kind:
                case "LARGE_OUT":
                    events += self.large_out(day)
                case "BURST":
                    events += self.burst(day)
                case "OFF_HOURS":
                    if state := self.pick_product(day):
                        event = self.out_event(day, state, self.ticket(state), OutReason.SALE)
                        hour = rng.choice((rng.uniform(21.5, 23.9), rng.uniform(0.5, 5.5)))
                        event.at = self.at(day, hour)
                        event.anomaly = self.anomaly_group("OFF_HOURS", "Sortie en pleine nuit.")
                        events.append(event)
                case "LARGE_ADJUSTMENT":
                    if state := self.pick_product(day, min_stock=10):
                        delta = -max(5, round(state.stock * rng.uniform(0.25, 0.45)))
                        events.append(
                            Event(
                                at=self.working_time(day),
                                kind="movement",
                                user=rng.choice(self.managers),
                                product=state,
                                movement_type=MovementType.ADJUSTMENT,
                                quantity=delta,
                                comment=rng.choice(VAGUE_ADJUSTMENTS),
                                exact=True,
                                anomaly=self.anomaly_group(
                                    "LARGE_ADJUSTMENT", "Ajustement important, motif vague."
                                ),
                            )
                        )
                case "FREQUENT_ADJUSTMENTS":
                    events += self.frequent_adjustments(day)
                case "LOSS_SPIKE":
                    if state := self.pick_product(day, min_stock=12):
                        quantity = max(6, round(state.data.ticket * rng.uniform(6, 10)))
                        event = self.out_event(
                            day,
                            state,
                            quantity,
                            OutReason.LOSS,
                            rng.choice(("Casse.", "Perte constatée.")),
                        )
                        event.exact = True
                        event.anomaly = self.anomaly_group("LOSS_SPIKE", "Perte inhabituelle.")
                        events.append(event)
                case "SUDDEN_VARIATION":
                    events += self.sudden_variation(day)
        return events

    def large_out(self, day: date) -> list[Event]:
        rng = self.rng
        for _ in range(5):
            state = self.pick_product(day)
            if state is None:
                return []
            quantity = max(
                math.ceil(state.data.ticket * rng.uniform(8, 14)),
                math.ceil(self.mean_demand(state, day) * 3),
            )
            if state.stock > quantity:
                event = self.out_event(day, state, quantity, OutReason.SALE)
                event.exact = True
                event.anomaly = self.anomaly_group("LARGE_OUT", "Sortie très supérieure à l'usage.")
                return [event]
        return []

    def burst(self, day: date) -> list[Event]:
        rng = self.rng
        state = self.pick_product(day, min_stock=8)
        if state is None:
            return []
        user = rng.choice(self.managers)
        group = self.anomaly_group("BURST", "Rafale de sorties par une même personne.")
        moment = self.working_time(day)
        events: list[Event] = []
        for _ in range(rng.randint(6, 9)):
            event = self.out_event(day, state, self.ticket(state), OutReason.SALE)
            event.at, event.user, event.anomaly = moment, user, group
            events.append(event)
            moment += timedelta(minutes=rng.randint(2, 7), seconds=rng.randint(0, 59))
        return events

    def frequent_adjustments(self, day: date) -> list[Event]:
        rng = self.rng
        state = self.pick_product(day, min_stock=10)
        if state is None:
            return []
        user = rng.choice(self.managers)
        group = self.anomaly_group("FREQUENT_ADJUSTMENTS", "Ajustements répétés sur un produit.")
        return [
            Event(
                at=self.working_time(day),
                kind="movement",
                user=user,
                product=state,
                movement_type=MovementType.ADJUSTMENT,
                quantity=rng.choice((-4, -3, -2, -1, 1, 2)),
                comment="Correction de stock.",
                exact=True,
                anomaly=group,
            )
            for _ in range(rng.randint(4, 5))
        ]

    def sudden_variation(self, day: date) -> list[Event]:
        rng = self.rng
        state = self.pick_product(day, min_stock=1)
        if state is None or state.data.profile not in (Profile.SMOOTH, Profile.TRENDING):
            return []
        total = math.ceil(self.mean_demand(state, day) * rng.uniform(4, 6))
        if state.stock <= total:
            return []
        group = self.anomaly_group("SUDDEN_VARIATION", "Sorties du jour très au-dessus de l'usage.")
        parts = rng.randint(3, 5)
        events: list[Event] = []
        for index in range(parts):
            quantity = total // parts + (1 if index < total % parts else 0)
            if quantity:
                event = self.out_event(day, state, quantity, OutReason.SALE)
                event.anomaly = group
                events.append(event)
        return events

    # ─── Applying events ──────────────────────────────────────────────

    def login(self, user: User, moment: datetime) -> None:
        key = (timezone.localdate(moment), user.pk)
        if key in self.logged_in:
            return
        self.logged_in.add(key)
        login_at = moment - timedelta(
            minutes=self.rng.randint(1, 25), seconds=self.rng.randint(0, 59)
        )
        self.audit(user, AuditAction.LOGIN, user, login_at, {})

    def apply(self, event: Event) -> None:
        match event.kind:
            case "movement":
                self.apply_movement(event)
            case "reception":
                self.apply_reception(event)
            case "cancel":
                self.apply_cancel(event)

    def apply_movement(self, event: Event) -> None:
        state = event.product
        if state is None:
            return
        quantity = event.quantity
        if event.movement_type == MovementType.OUT:
            if quantity > state.stock:
                if event.exact or state.stock == 0:
                    if event.reason == OutReason.SALE:
                        self.summary.lost_sales += 1
                    return
                quantity = state.stock
            delta = -quantity
        else:
            delta = quantity
            if state.stock + delta < 0:
                return
        self.record(
            state,
            event.movement_type,
            quantity,
            delta,
            event.at,
            event.user,
            reason=event.reason,
            comment=event.comment,
            anomaly=event.anomaly,
        )

    def record(
        self,
        state: ProductState,
        movement_type: str,
        quantity: int,
        delta: int,
        moment: datetime,
        user: User,
        *,
        reason: str | None = None,
        comment: str = "",
        line: LineState | None = None,
        anomaly: InjectedAnomaly | None = None,
    ) -> None:
        """One movement, as ``record_movement`` writes it: stock, alerts, audit entry."""
        self.login(user, moment)
        before = state.stock
        state.stock += delta
        created_at = min(moment + timedelta(seconds=self.rng.randint(5, 90)), self.now)
        movement = StockMovement(
            product=state.obj,
            movement_type=movement_type,
            reason=reason,
            quantity=quantity,
            quantity_after=state.stock,
            occurred_at=moment,
            supplier=state.supplier.obj if movement_type == MovementType.IN else None,
            purchase_order_line=line.obj if line else None,
            created_by=user,
            comment=comment,
            created_at=created_at,
        )
        self.movements.append((movement, before, anomaly))
        self.summary.movements[
            movement_type if movement_type != MovementType.OUT else str(reason)
        ] += 1
        self.evaluate_alerts(state, moment)
        if len(self.movements) >= CHUNK:
            self.flush_movements()

    def evaluate_alerts(self, state: ProductState, moment: datetime) -> None:
        """Same rule as ``inventory.services.evaluate_stock_alerts``."""
        wanted: str | None = None
        if state.stock == 0:
            wanted = AlertType.OUT_OF_STOCK
        elif state.stock <= state.min_threshold:
            wanted = AlertType.LOW_STOCK
        current = state.open_alert
        if current is not None and current.type != wanted:
            current.resolved_at = moment
            state.open_alert = None
        if wanted is not None and state.open_alert is None:
            alert = Alert(
                product=state.obj,
                type=wanted,
                message=stock_alert_message(wanted, state.stock, state.min_threshold),
                context={"quantity": state.stock, "min_threshold": state.min_threshold},
                created_at=moment,
            )
            self.alerts.append(alert)
            state.open_alert = alert

    def apply_reception(self, event: Event) -> None:
        order = event.order
        if order is None:
            return
        if order.obj.status in (OrderStatus.RECEIVED, OrderStatus.CANCELLED):
            return
        received: dict[str, int] = {}
        comment = f"Réception de la commande {order.obj.number}"
        for line, quantity in event.deliveries:
            quantity = min(quantity, line.quantity - line.received)
            if quantity <= 0:
                continue
            self.record(
                line.product,
                MovementType.IN,
                quantity,
                quantity,
                event.at,
                event.user,
                comment=comment,
                line=line,
            )
            line.received += quantity
            line.product.on_order -= quantity
            received[str(line.obj.pk)] = quantity
            if self.rng.random() < 0.025:
                self.schedule_return(line, quantity, event.at)
        if not received:
            return
        before = order.obj.status
        if all(line.received == line.quantity for line in order.lines):
            order.obj.status = OrderStatus.RECEIVED
            order.obj.received_at = event.at
        else:
            order.obj.status = OrderStatus.PARTIALLY_RECEIVED
        order.obj.updated_at = event.at
        self.audit(
            event.user,
            AuditAction.PO_RECEIVE,
            order.obj,
            event.at,
            {
                "lines": received,
                "status": [before, order.obj.status],
                "received_at": jsonable(event.at),
            },
        )

    def schedule_return(self, line: LineState, received: int, moment: datetime) -> None:
        day = self.next_open(timezone.localdate(moment) + timedelta(days=self.rng.randint(1, 3)))
        self.scheduled[day].append(
            Event(
                at=self.working_time(day),
                kind="movement",
                user=self.rng.choice(self.managers),
                product=line.product,
                movement_type=MovementType.OUT,
                quantity=min(received, self.rng.randint(1, 3)),
                reason=OutReason.RETURN_TO_SUPPLIER,
                comment=f"Retour fournisseur : colis endommagé à la livraison "
                f"({line.obj.order.number}).",
                exact=True,
            )
        )

    def apply_cancel(self, event: Event) -> None:
        order = event.order
        if order is None:
            return
        if order.obj.status in (OrderStatus.RECEIVED, OrderStatus.CANCELLED):
            return
        remaining = {str(line.obj.pk): line.quantity - line.received for line in order.lines}
        for line in order.lines:
            line.product.on_order -= line.quantity - line.received
        before = order.obj.status
        order.obj.status = OrderStatus.CANCELLED
        order.obj.cancelled_at = event.at
        note = f"Annulation : {event.cancel_reason}"
        order.obj.notes = f"{order.obj.notes}\n{note}" if order.obj.notes else note
        order.obj.updated_at = event.at
        self.audit(
            event.user,
            AuditAction.PO_CANCEL,
            order.obj,
            event.at,
            {
                "status": [before, OrderStatus.CANCELLED],
                "reason": event.cancel_reason,
                "cancelled_quantities": remaining,
            },
        )

    # ─── Writing ──────────────────────────────────────────────────────

    def flush_movements(self) -> None:
        if not self.movements:
            return
        StockMovement.objects.bulk_create([movement for movement, _, _ in self.movements])
        for movement, before, anomaly in self.movements:
            state_name = str(movement.product)
            label = MOVEMENT_LABELS[movement.movement_type]
            self.audit(
                movement.created_by,
                AuditAction.STOCK_MOVEMENT,
                movement,
                movement.created_at,
                {
                    "product": movement.product.pk,
                    "movement_type": movement.movement_type,
                    "reason": movement.reason,
                    "quantity": movement.quantity,
                    "quantity_before": before,
                    "quantity_after": movement.quantity_after,
                    "occurred_at": jsonable(movement.occurred_at),
                    "supplier": movement.supplier.pk if movement.supplier else None,
                    "purchase_order_line": (
                        movement.purchase_order_line.pk if movement.purchase_order_line else None
                    ),
                    "comment": movement.comment,
                },
                target_repr=f"{label} de {abs(movement.quantity)} · {state_name}",
            )
            if anomaly is not None:
                self.anomaly_rows.append(
                    AnomalyRow(
                        movement_id=movement.pk,
                        kind=anomaly.kind,
                        group=anomaly.group,
                        product_reference=movement.product.reference,
                        occurred_at=movement.occurred_at,
                        user_email=movement.created_by.email,
                        quantity=movement.quantity,
                        description=anomaly.description,
                    )
                )
                self.summary.anomalies[anomaly.kind] += 1
        self.movements = []

    def flush_audits(self) -> None:
        if self.audits:
            AuditLog.objects.bulk_create(self.audits)
            self.summary.audit_entries += len(self.audits)
            self.audits = []

    def finish(self) -> None:
        """Write what is still buffered, then the orders' final state and the alerts."""
        self.flush_movements()
        self.flush_audits()
        PurchaseOrder.objects.bulk_update(
            [order.obj for order in self.orders],
            ["status", "received_at", "cancelled_at", "notes", "updated_at"],
            batch_size=1000,
        )
        lines = [line for order in self.orders for line in order.lines]
        for line in lines:
            line.obj.quantity_received = line.received
        PurchaseOrderLine.objects.bulk_update(
            [line.obj for line in lines], ["quantity_received"], batch_size=2000
        )
        Alert.objects.bulk_create(self.alerts, batch_size=2000)
        for order in self.orders:
            self.summary.orders[order.obj.status] += 1
        self.summary.alerts_total = len(self.alerts)
        self.summary.alerts_open = sum(1 for alert in self.alerts if alert.resolved_at is None)
        recompute_quantities()

    # ─── Main loop ────────────────────────────────────────────────────

    def opening_stock(self) -> None:
        """First working day, as the doors open: the opening inventory, entered as entries
        (before any sale of the day, so the running stock is never negative)."""
        day = self.next_open(self.start)
        opening = self.day_start.hour + self.day_start.minute / 60 + 0.05
        for state in self.products:
            data = state.data
            days = 60 if data.profile == Profile.DEAD else self.rng.uniform(12, 30)
            quantity = state.min_threshold + math.ceil(data.base * days)
            quantity = math.ceil(quantity / data.pack) * data.pack
            self.record(
                state,
                MovementType.IN,
                quantity,
                quantity,
                self.at(day, opening),
                self.admin,
                comment="Stock d'ouverture (inventaire initial).",
            )

    def run(self) -> Summary:
        self.build_catalog()
        self.opening_stock()
        day = self.next_open(self.start)
        first = True
        while day <= self.today:
            open_day = self.is_open(day)
            events: list[Event] = []
            if open_day:
                if not first:
                    self.place_orders(day)
                events += self.sales(day)
                events += self.ordinary_outs(day)
                events += self.monthly_count(day)
            events += self.scheduled.pop(day, [])
            if not first:
                events += self.anomalies(day, open_day)
            for event in sorted(events, key=lambda e: e.at):
                if event.at <= self.now:
                    self.apply(event)
            first = False
            day += timedelta(days=1)
        self.finish()
        return self.summary


def sales_volume(products: tuple[ProductData, ...]) -> float:
    """Rough number of sales per working day of ``products``."""
    return sum(p.base / p.ticket for p in products if p.profile != Profile.DEAD)


def initial_threshold(data: ProductData, supplier: SupplierData) -> int:
    """The seuil minimal set when the product was created: demand over the supplier's
    usual delay (late deliveries included) plus a safety margin that grows with the
    spread of demand; a single intermittent or lumpy order counts too."""
    if data.profile == Profile.DEAD:
        return max(2, math.ceil(data.base * 3))
    late_days = (1 - supplier.reliability) * (supplier.lead_std + 1)
    lead_working_days = (supplier.lead_time_days + late_days) * 5 / 7
    safety = {Profile.SMOOTH: 4, Profile.TRENDING: 5, Profile.ERRATIC: 7}.get(data.profile, 3)
    units = data.base * (lead_working_days + safety)
    if data.profile == Profile.INTERMITTENT:
        units += data.base / 0.25
    elif data.profile == Profile.LUMPY:
        units += 1.5 * data.base / 0.15
    return max(2, math.ceil(units))


def recompute_quantities() -> None:
    """Every product's quantity as the sum of its movements (the stock's only source)."""
    movements = StockMovement.objects.filter(product=OuterRef("pk")).order_by().values("product")
    Product.objects.update(
        quantity=Coalesce(Subquery(movements.annotate(total=Sum(DELTA)).values("total")), 0),
        updated_at=Coalesce(
            Subquery(movements.annotate(last=Max("created_at")).values("last")), "created_at"
        ),
    )
