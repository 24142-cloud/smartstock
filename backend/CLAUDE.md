# SmartStock backend — CLAUDE.md

Django REST API for SmartStock. Read the root `CLAUDE.md` first (product mindset,
definition of done, Git rules). This file covers backend rules only.

---

## Stack

| Purpose            | Library                                                        |
|--------------------|----------------------------------------------------------------|
| Language           | Python 3.12+                                                   |
| Framework          | Django 5.2 LTS, Django REST Framework                          |
| Auth               | djangorestframework-simplejwt (rotation + blacklist)           |
| API schema / docs  | drf-spectacular (OpenAPI 3, Swagger UI at `/api/docs/`)        |
| Filtering          | django-filter                                                  |
| Database           | PostgreSQL 16+ via psycopg 3                                   |
| Config             | django-environ (`.env`)                                        |
| Background jobs    | Celery + Redis (worker + beat)                                 |
| Data / ML          | pandas, NumPy, scikit-learn                                    |
| Charts in reports  | Matplotlib                                                     |
| Exports            | openpyxl (Excel), ReportLab (PDF)                              |
| Serving            | gunicorn, whitenoise (admin static files)                      |
| Dev / quality      | ruff, pyright, pytest, pytest-django, pytest-cov, factory-boy, time-machine |

Pin versions in `requirements/base.txt` and `requirements/dev.txt`.
Tool config (ruff, pytest, coverage) lives in `pyproject.toml`.

---

## Layout

```
backend/
├── config/
│   ├── settings/          # base.py, dev.py, test.py, prod.py
│   ├── urls.py            # /api/v1/..., /api/schema/, /api/docs/, /admin/
│   ├── celery.py
│   └── wsgi.py / asgi.py
├── apps/
│   ├── core/              # SystemSettings, AuditLog, base permissions, pagination,
│   │                      # exception handler, shared enums and utils
│   ├── accounts/          # custom User + roles, auth endpoints, user management
│   ├── catalog/           # Category, Supplier, Product
│   ├── inventory/         # StockMovement, PurchaseOrder, Alert
│   ├── analytics/         # AnalyticsRun, Forecast, Recommendation, Anomaly,
│   │   │                  # ProductClassification
│   │   ├── services/
│   │   │   ├── data.py            # querysets → pandas DataFrames (only ORM access)
│   │   │   ├── abc_xyz.py
│   │   │   ├── forecasting/       # base.py (Forecaster), baselines.py,
│   │   │   │                      # statistical.py, ml.py, global_model.py, selection.py
│   │   │   ├── replenishment.py
│   │   │   ├── simulation.py
│   │   │   └── anomalies/         # base.py (AnomalyDetector), rules.py, ml.py, ensemble.py
│   │   └── tasks.py               # Celery tasks
│   ├── dashboard/         # aggregated read endpoints
│   └── reports/           # report builders + PDF / Excel renderers
├── requirements/
├── pyproject.toml
├── Dockerfile
└── manage.py
```

Inside each app: `models.py`, `services.py` (all writes), `selectors.py` (complex reads),
`serializers.py`, `views.py`, `urls.py`, `permissions.py`, `filters.py`, `admin.py`,
`tests/`.

Architecture rules:
- Views / viewsets are thin: validate with a serializer, call a service or selector,
  return a response. No business logic in serializers or views, no signals for business
  logic (call services explicitly so the flow is readable and testable).
- Analytics math functions take and return pandas DataFrames / dataclasses — no ORM
  inside them. Only `analytics/services/data.py` talks to the ORM.
- Every list endpoint uses `select_related` / `prefetch_related`; tests check the number
  of queries (`django_assert_num_queries`) so there is no N+1.

---

## API conventions

- Base path `/api/v1/`, DRF routers + ViewSets, JSON in `snake_case`.
- Pagination: `?page=&page_size=` (default 25, max 100) →
  `{count, next, previous, results}`.
- Filtering with django-filter, `?search=` for text search, `?ordering=` for sorting.
- One error format for every error, produced by a custom exception handler:
  `{"type": "validation_error" | "not_found" | "permission_denied" | "conflict" | ...,
  "detail": "<message en français>", "errors": {"field": ["message"]}}`.
  User-facing messages are in French.
- Every endpoint is annotated with `@extend_schema` (summary, parameters, responses,
  examples) so the OpenAPI schema is complete and the generated frontend types are exact.
- Stock movements: create, list, retrieve only. Update / delete return 405.
- Business conflicts (stock exit larger than available, analytics run already running)
  return 409 with a clear French message.
- Login endpoint is throttled (e.g. 5 attempts / minute per IP).

### Endpoints

Full specification (bodies, responses, status codes, filters, permission matrix):
`docs/api/endpoints.md` — follow it exactly.

| Area       | Endpoints |
|------------|-----------|
| Auth       | `POST auth/login/`, `POST auth/refresh/`, `POST auth/logout/` (blacklists refresh), `GET/PATCH auth/me/`, `POST auth/change-password/` |
| Users      | `users/` CRUD (admin only; "delete" = deactivate), `users/{id}/set-password/` (forgotten passwords are reset by an admin) |
| Catalog    | `categories/` (+ product count, `{id}/products/`), `suppliers/` (+ `{id}/supply-history/`, `{id}/lead-time-stats/`), `products/` (filters: category, supplier, `stock_status=ok\|low\|out`, abc_class, xyz_class, is_active; search name/reference; `{id}/movements/`, `{id}/insights/` = stock, forecast, classification, recommendation, open anomalies in one call, `{id}/stock-history/`) |
| Inventory  | `movements/` (filters: type, reason, product, user, purchase order, date range), `purchase-orders/` with nested `lines` (+ `{id}/receive/` with a quantity per line, `{id}/cancel/`), `alerts/` (filters: open/resolved, type, product; + `{id}/resolve/` for `CLASS_CHANGE` only) |
| Dashboard  | `dashboard/summary/`, `dashboard/movements-chart/?period=`, `dashboard/top-products/?order=most\|least&days=30` |
| Analytics  | `analytics/runs/` (POST = trigger a module or `ALL`, GET = history and status), `analytics/forecasts/` (+ `overview/`, `by-product/{product_id}/`), `analytics/recommendations/` (+ `summary/`, `create-orders/` = selected recommendations → one order per supplier, `{id}/dismiss/`), `analytics/anomalies/` (+ `{id}/review/`), `analytics/classifications/` (+ `matrix/`, `pareto/`) |
| Reports    | `reports/stock-state/`, `reports/product-performance/`, `reports/movements/` — each with `?format=json\|pdf\|xlsx` and period filters |
| System     | `settings/` (GET / PATCH, admin), `settings/public/` (company name, currency, time zone, working days / hours — all roles), `audit-logs/` (admin), `notifications/summary/` (open alerts + new high-risk anomalies, for the header bell), `health/` (public: database + Redis) |

---

## Data model

Custom user from the very first migration: `AUTH_USER_MODEL = "accounts.User"`
(subclass of `AbstractUser`, email as login, `role` = `ADMIN` | `MANAGER`).

Entities from spec §9, plus additions (➕) that spec §6 and §7 need. Every column, type,
default, constraint and index is in `docs/database/erd.md` — follow it exactly.

- **User** — email (unique, login), first/last name, phone, role, is_active.
- **Category** — name (unique), description, is_active.
- **Supplier** — name, contact person, phone, email, address, ➕`lead_time_days`, is_active.
- **Product** — name, reference (unique), description, category, unit_price, quantity
  (read-only outside services), min_threshold, supplier, ➕`lead_time_days` (optional
  override), ➕`is_active`, timestamps.
- **StockMovement** — product, `movement_type` (`IN`, `OUT`, `ADJUSTMENT`), ➕`reason`
  for OUT (`SALE`, `INTERNAL_USE`, `LOSS`, `RETURN_TO_SUPPLIER`), quantity (for
  ADJUSTMENT: signed delta), quantity_after, `occurred_at`, supplier (IN only),
  ➕`purchase_order_line` (optional, IN only), `created_by`, comment, `created_at`.
  `occurred_at` may be at most 7 days in the past and never in the future (5 min tolerance).
- ➕**PurchaseOrder** — number (e.g. `CMD-2026-0042`), supplier, status (`PENDING`,
  `PARTIALLY_RECEIVED`, `RECEIVED`, `CANCELLED` — **derived from its lines**, never typed),
  ordered_at, expected_at, received_at (set when the last line is complete), cancelled_at,
  created_by, notes, timestamps.
- ➕**PurchaseOrderLine** — order, product, quantity, quantity_received, unit_cost,
  recommendation (optional, unique). One line per product per order; every product on an
  order has the order's supplier as its main supplier (checked by the service → 400).
- **Alert** — product, type (`LOW_STOCK`, `OUT_OF_STOCK`, ➕`CLASS_CHANGE`), message,
  context (JSON), created_at, resolved_at, resolved_by (null = automatic).
- ➕**AnalyticsRun** — parent (steps of an `ALL` chain), module (`ABC_XYZ`, `FORECAST`,
  `REPLENISHMENT`, `ANOMALIES`, `ALL`), status (`QUEUED`, `RUNNING`, `SUCCESS`, `FAILED`),
  triggered_by (null = schedule / CLI), celery_task_id, created_at, started_at,
  finished_at, parameters (JSON), summary (JSON), error.
- **Forecast** — run, product, model_name, model_params (JSON), period_start, horizon,
  predicted_qty, lower, upper, actual_qty (nullable, filled later), metrics (JSON),
  feature_importances (JSON, nullable), is_low_confidence, explanation (French).
- **Recommendation** — run, product, the inputs used (avg_daily_demand, demand_std_daily,
  lead_time_mean_days, lead_time_std_days, service_level, on_hand, pending_qty,
  inventory_position, days_of_cover), safety_stock, reorder_point, eoq, suggested_qty,
  suggested_date, priority, estimated_cost, within_budget, budget_note, simulation (JSON),
  rationale (French), status (`OPEN`, `ORDERED`, `DISMISSED`), decided_by, decided_at,
  dismiss_reason.
- **Anomaly** — run, product, movement (nullable), ➕user (who made the movements),
  ➕related_movements (M2M, for bursts / variations), kind (`LARGE_OUT`, `BURST`,
  `SUDDEN_VARIATION`, `STOCK_INCONSISTENCY`, `LARGE_ADJUSTMENT`, `FREQUENT_ADJUSTMENTS`,
  `LOSS_SPIKE`, `OFF_HOURS`, `ML_OUTLIER`), score, risk_level (`LOW`, `MEDIUM`, `HIGH`),
  explanation, contributing_factors (JSON), ➕fingerprint (unique: the same anomaly is
  never flagged twice), occurred_at, detected_at, status (`NEW`, `CONFIRMED`,
  `JUSTIFIED`, `FALSE_POSITIVE`), review_comment, reviewed_by, reviewed_at.
- **ProductClassification** — run, product, abc_class, xyz_class, demand_profile,
  demand_qty, consumption_value, value_share, cumulative_share, cv, adi, cv2,
  previous_abc_class, previous_xyz_class, period_start, period_end.
- ➕**SystemSettings** (singleton) — company name, currency (default `MRU`), ABC cut-offs
  (80 % / 95 %), XYZ cut-offs (CV 0.5 / 1.0), service level per ABC class, ordering cost,
  holding cost rate, purchase budget (optional), forecast horizon, simulation months,
  anomaly thresholds and ensemble weights, IsolationForest contamination, ➕working days
  (default Monday–Friday) and working hours (default 08:00–18:00, used by the `OFF_HOURS`
  rule), nightly analytics on/off.
- ➕**AuditLog** — actor (`on_delete=PROTECT`, null = system), action (`CREATE`, `UPDATE`,
  `ARCHIVE`, `DELETE`, `LOGIN`, `LOGIN_FAILED`, `LOGOUT`, `PASSWORD_CHANGE`,
  `STOCK_MOVEMENT`, `PO_RECEIVE`, `PO_CANCEL`, `RECOMMENDATION_ORDER`,
  `RECOMMENDATION_DISMISS`, `ANOMALY_REVIEW`, `ALERT_RESOLVE`, `ANALYTICS_RUN`,
  `SETTINGS_CHANGE`), target type + id + repr, changes (JSON before/after), ip, created_at.

`TIME_ZONE = "Africa/Nouakchott"`; timestamps stored in UTC.

Field and database rules:
- Money: `DecimalField(max_digits=12, decimal_places=2)` — never float in the database.
- Quantities: `PositiveIntegerField` (signed `IntegerField` only for adjustment deltas).
- PostgreSQL constraints, not just Python checks:
  `CheckConstraint(quantity >= 0)` on Product; partial `UniqueConstraint` on Alert
  `(product, type)` where `resolved_at IS NULL` (one open alert per type).
- Indexes on StockMovement `(product, occurred_at)`, `(movement_type, occurred_at)`,
  `(created_by, occurred_at)`.
- Movement foreign keys use `on_delete=PROTECT`.
- Partial `UniqueConstraint` on AnalyticsRun `(module)` where status is `QUEUED` or
  `RUNNING` (one active run per module); `UniqueConstraint` on PurchaseOrderLine
  `(order, product)` and on `recommendation`; per-type `CheckConstraint`s on
  StockMovement (IN needs a supplier, OUT a reason, ADJUSTMENT a comment).
- PostgreSQL triggers (in a migration) refuse `UPDATE` / `DELETE` on `StockMovement` and
  `AuditLog`. `pg_trgm` extension + GIN trigram indexes on product name and reference for
  `?search=`. The full list is in `docs/database/erd.md` § 3; a test checks they exist.

**Demand** = OUT movements with reason `SALE` or `INTERNAL_USE`. `LOSS` and
`RETURN_TO_SUPPLIER` are not demand, but anomaly detection uses them.

---

## Domain rules (must always hold)

Stock integrity:
1. `Product.quantity` is never edited directly — not in serializers, admin or views. It
   changes only through `inventory.services.record_movement(...)`.
2. `record_movement` runs in `transaction.atomic()`, locks the product row with
   `select_for_update()`, refuses an OUT larger than the available quantity
   (`InsufficientStockError` → 409), updates the quantity, stores `quantity_after`,
   re-evaluates alerts and writes the audit log.
3. Movements are immutable. A mistake is corrected with an `ADJUSTMENT` that has a
   mandatory comment.
4. Receiving a purchase order (`receive_purchase_order`) takes a quantity per line
   (partial allowed), creates one IN movement per received line through
   `record_movement`, increments `quantity_received`, then recomputes the order status
   from its lines (`PARTIALLY_RECEIVED`, or `RECEIVED` + `received_at` when every line is
   complete) — all in one transaction. Cancelling a partially received order cancels the
   remaining quantities; received stock stays.
5. "Delete" a product, category, supplier or user that has history = archive
   (`is_active=False`). Hard delete only when nothing references it. A category that
   still has active products cannot be deleted: 409 with the number of products
   concerned (« Impossible de supprimer cette catégorie : 3 produits actifs y sont
   rattachés. »).

Alerts:
- `LOW_STOCK` when `0 < quantity <= min_threshold`; `OUT_OF_STOCK` when `quantity == 0`.
- Opened and resolved automatically by `record_movement`; history is kept.

Roles — enforced with DRF permission classes on every endpoint
(`IsAdmin`, `IsAdminOrReadOnly`, `IsAuthenticatedStaff`):

| Capability                                                   | Admin | Gestionnaire |
|--------------------------------------------------------------|:-----:|:------------:|
| Manage users, system settings, view audit log                |  ✅   |      ❌      |
| Create / edit / archive products, categories, suppliers     |  ✅   |  read only   |
| Record IN / OUT / ADJUSTMENT movements (adjustment: comment required), create and receive purchase orders |  ✅   |      ✅      |
| Dashboard, alerts, forecasts, recommendations, ABC/XYZ       |  ✅   |      ✅      |
| Review anomalies, act on recommendations                     |  ✅   |      ✅      |
| Trigger an analytics run                                     |  ✅   |      ❌      |
| Reports and PDF / Excel exports                              |  ✅   |      ✅      |

---

## Analytics (spec §6)

Principles (spec §7, §10):
- Every prediction is an **estimate** with a range, never a guaranteed value.
- Every model is compared with a naive baseline; if it doesn't beat it, the baseline is used.
- Time-series data is always split **chronologically** (rolling origin /
  `TimeSeriesSplit`) — never a random split.
- Products with < 8 weeks of demand use the global model and are flagged "confiance faible".
- Every stored result has a short French explanation the UI can show as is, e.g.
  « Commander 120 unités avant le 12/03 : le stock projeté passera sous le point de
  commande dans 9 jours. »
- Every result is linked to its `AnalyticsRun` (date, parameters, metrics).

Execution:
- Celery tasks per module; `ALL` runs a chain: ABC/XYZ → forecasting → replenishment →
  anomalies (each step uses the previous one).
- Only one run of a module at a time (a new trigger while one is running → 409).
- Celery beat runs `ALL` every night at 02:00 when enabled in SystemSettings.
- Management commands do the same from the CLI: `compute_abc_xyz`, `run_forecasts`,
  `compute_replenishment`, `detect_anomalies`, `run_all_analytics`, `evaluate_models`.
- Tests run Celery eagerly (`CELERY_TASK_ALWAYS_EAGER = True` in test settings).

Task design rule (applies to every analytics module):
- Analytics tasks are **small, idempotent and resumable**: one task = one module, or one
  batch of products, each well under a few minutes (soft limit 4 min, hard 5 min).
- Steps are **chained through the `AnalyticsRun` record**, not a Celery `chain()`: a task
  executes its step (`services/runs.py: execute`), then looks up the next `QUEUED` step of
  the parent in the database and sends it. The database is the only source of truth.
- Re-running a step never duplicates results: a step first deletes its own results, then
  writes them again; open alerts are refreshed, not duplicated; a step already
  `SUCCESS` / `FAILED` delivered again is skipped. `acks_late` redelivers a step whose
  worker died; a run still active after 30 min is marked `FAILED` « Interrompue ».
- The broker (`CELERY_BROKER_URL`, default `REDIS_URL`) and the nightly trigger
  (`ANALYTICS_NIGHTLY_CRON`, default `0 2 * * *`) are configuration: Redis + Celery beat
  locally, anything Celery supports elsewhere — the engine depends on no hosting platform.
- Management commands (`compute_abc_xyz`, `run_all_analytics`) create the same records and
  execute the steps in-process, without a broker.

### 1. ABC/XYZ classification — `abc_xyz.py`
- Period: last 12 months (configurable).
- ABC: consumption value = Σ demand quantity × unit_price. Sort descending; cumulative
  share ≤ 80 % → A, ≤ 95 % → B, rest → C.
- XYZ: CV = std / mean of **monthly** demand. CV ≤ 0.5 → X, ≤ 1.0 → Y, > 1.0 → Z.
  No demand at all → Z, flagged "aucune demande".
- Demand profile (Syntetos–Boylan): ADI and CV² → smooth / erratic / intermittent / lumpy.
  Used by forecasting to choose candidate models.
- Stored per run, so the UI can show class history and transitions; a `CLASS_CHANGE`
  alert is raised when an A product changes class (closed by hand: `alerts/{id}/resolve/`).
- Each matrix cell has management advice (AX: regular orders, tight control; AZ: higher
  safety stock, close watch; CZ: order on demand, reduce stock), and the ABC class sets
  the service level used by replenishment.

### 2. Demand forecasting — `forecasting/`
- Weekly demand per product (missing weeks = 0). Default horizon 4 weeks (max 12).
- Candidate models, all implementing `Forecaster` (`fit`, `predict`, `name`):
  - Baselines: naive, seasonal naive (52 weeks when history allows), moving average.
  - Statistical (NumPy): simple exponential smoothing, Holt, Croston and SBA for
    intermittent / lumpy demand.
  - ML (scikit-learn): `Ridge`, `RandomForestRegressor`, `HistGradientBoostingRegressor`
    on lags (1, 2, 3, 4, 8, 52 when available), rolling mean/std/min/max, week of year
    and month as sin/cos, trend index, unit price.
  - Global model: one `HistGradientBoostingRegressor` trained on all products with
    product features (category, ABC/XYZ class, demand profile). Used for short histories
    and as an extra candidate.
- Model selection per product by rolling-origin backtest on WAPE, with small
  hyperparameter grids tuned inside the time-series CV. The demand profile limits the
  candidates (Croston / SBA for intermittent and lumpy).
- Metrics: MAE, RMSE, WAPE (Σ|error| / Σ actual), bias. No plain MAPE (breaks on zeros).
- Interval: empirical 10th–90th percentiles of backtest residuals (80 %).
- When the real week is over, `actual_qty` is filled automatically so the UI can show
  forecast vs actual.
- Implementation (`services/forecasting/`, `services/forecasts.py`): horizon 1 is next week —
  the week in progress is skipped, also in backtests (`TimeSeriesSplit(gap=1)`, 3 origins);
  one task forecasts 10 products (`BATCH_SIZE`), the global model is refitted per batch;
  every model uses `n_jobs=1`. `actual_qty` is filled at the start of each run and by the
  `analytics.fill_forecast_actuals` beat task (01:30).

### 3. Replenishment — `replenishment.py`, `simulation.py`
With d = forecast average daily demand, σ = std of daily demand, L = mean lead time,
σ_L = lead-time std:
- Service level from ABC class (A 98 % → z = 2.05, B 95 % → 1.65, C 90 % → 1.28),
  editable in SystemSettings.
- L and σ_L per supplier from purchase-order history (`ordered_at` → `received_at`);
  fallback to `lead_time_days` when history is too short.
- Safety stock `SS = z × √(L × σ² + d² × σ_L²)`; reorder point `ROP = d × L + SS`.
- Inventory position = on-hand + remaining quantities (`quantity − quantity_received`) of
  purchase-order lines whose order is `PENDING` or `PARTIALLY_RECEIVED`.
- `EOQ = √(2 × D × S / H)` (D annual demand, S ordering cost, H = unit_price × holding rate).
- If position ≤ ROP: suggested quantity = max(EOQ, ROP − position).
- Suggested order date = today + max(0, (position − ROP) / d) days.
- Priority from days of cover (position / d): HIGH ≤ L, MEDIUM ≤ L + 7, else LOW; ties by
  ABC class.
- Optional budget: pick orders by priority and stock-out risk until the budget is used;
  report what was left out and why.
- Policy simulation: replay the last N months day by day, recommended (ROP, Q) vs the
  current static `min_threshold` — stock-out days, fill rate, average stock value,
  holding + ordering cost. Stored in `Recommendation.simulation`.
- `create-orders` action: the user selects recommendations; the service groups them by
  the product's main supplier and creates **one `PENDING` order per supplier, one line per
  recommendation**, marks them `ORDERED` — all or nothing in one transaction.
- L and σ_L use `ordered_at → received_at` of fully received orders.

### 4. Anomaly detection — `anomalies/`
Rule detectors (explainable):
- Large OUT: robust z-score per product with median and MAD (|z| > 3.5).
- Bursts: ≥ 5 movements on the same product by the same user within 60 minutes.
- Sudden variation: daily net change far outside the product's usual range.
- Inconsistency: stock recomputed from movements ≠ `Product.quantity`; large or frequent
  adjustments; loss spikes; movements outside working days / hours (from SystemSettings,
  evaluated in `Africa/Nouakchott` time).

ML detectors on movement features (quantity / product median, hour, weekday, minutes
since previous movement on the product, reason, user's share of movements, deviation
from the user's usual behaviour): `IsolationForest` and `LocalOutlierFactor`
(novelty mode), each implementing `AnomalyDetector`, scores normalized to 0–1.

- Ensemble score = weighted rule hits + ML scores → LOW / MEDIUM / HIGH (thresholds in
  SystemSettings). `contributing_factors` lists the rules that fired and the top features.
- Movements marked `FALSE_POSITIVE` or `JUSTIFIED` are excluded from ML training on the
  next run and are not flagged again for the same reason.
- Evaluation on injected anomalies: precision, recall, F1, PR curve; rules vs ML vs
  ensemble.

---

## Demo data — `seed_demo_data`

`python manage.py seed_demo_data --months 18 --seed 42 [--reset]`, deterministic:
- Realistic business: ~8 categories (Alimentation, Boissons, Hygiène, Entretien,
  Fournitures de bureau, Électronique, Quincaillerie, Cosmétiques), ~10 suppliers with
  plausible names, +222 phone numbers and their own lead-time mean / variability,
  ~60 products with real French names, references and coherent MRU prices.
- Demand behaviours: smooth, trending, seasonal, erratic, intermittent, lumpy, dead stock.
- 18 months of movements by several users with realistic working hours, a full
  purchase-order history with real delays, some pending orders.
- ~1–2 % injected anomalies of every kind; their IDs go to
  `docs/evaluation/injected_anomalies.csv` (ground truth — never a model field).
- Two demo accounts (admin and gestionnaire) whose password comes from `DEMO_PASSWORD`
  in `.env`; login info is printed at the end.
- May use `bulk_create` for speed, but ends by recomputing every quantity from movements
  and running the consistency check; then runs `run_all_analytics` so every page has data.

---

## Reports and exports

- Builders in `reports/` return plain data; renderers turn it into JSON, PDF or Excel.
- PDF (ReportLab): header with company name, report title, period and generation date;
  clean tables; Matplotlib charts; page numbers.
- Excel (openpyxl): styled header row, frozen header, auto-filter, number and date
  formats, sensible column widths, one sheet per section.
- Reports: stock state (quantity, value, status per product), product performance
  (demand, turnover, days of cover, ABC/XYZ), movement history for a period.

---

## Security

- All secrets and environment-specific values from `.env` (django-environ);
  `.env.example` kept complete.
- `prod.py`: `DEBUG = False`, strict `ALLOWED_HOSTS`, secure cookies, HSTS, gunicorn.
- Django password validators on; login throttling; JWT access 15 min, refresh 7 days
  with rotation and blacklist.
- No raw SQL built with string formatting. Validate every input in serializers.

---

## Testing

The tests each requirement needs are listed in `docs/requirements-traceability.md`.

- pytest + pytest-django + factory-boy; `time-machine` for time-dependent logic.
- **Services**: OUT larger than stock is rejected and nothing is saved; quantity always
  equals the sum of movements; alert boundaries (`quantity == min_threshold` → LOW_STOCK,
  0 → OUT_OF_STOCK) and auto-resolution; purchase orders: products of another supplier
  refused, reception per line, partial → `PARTIALLY_RECEIVED`, last line → `RECEIVED` +
  `received_at`, cancel after partial reception; `create-orders` makes one order per
  supplier and rolls back entirely if one recommendation is not `OPEN`.
- **API**: every endpoint × every role (allowed / 403 / 401), validation errors in the
  standard format, 405 on movement update/delete, query counts on list endpoints.
- **Analytics**: tiny hand-made DataFrames with known answers (ABC on 5 products, CV and
  ADI thresholds, EOQ / SS / ROP formulas, an obvious outlier is flagged, chronological
  split never leaks future data, Croston on an intermittent series).
- **Evaluation**: `evaluate_models` writes `docs/evaluation/report.md` + Matplotlib PNGs —
  forecast metrics of every candidate vs baselines per demand profile, how often each
  model wins, anomaly precision / recall / F1 and PR curve (rules vs ML vs ensemble),
  policy simulation results, ABC/XYZ matrix and Pareto chart.
- Coverage ≥ 85 % on `inventory` services and `analytics`.
