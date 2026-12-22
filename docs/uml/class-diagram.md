# Diagrammes de classes — SmartStock

> Livrable n° 2 du cahier des charges (§11) — diagrammes UML de classes.
> Les noms de classes, d'attributs et d'énumérations sont ceux du code (anglais) ; ils
> correspondent exactement aux tables de `docs/database/erd.md` et aux ressources de
> `docs/api/endpoints.md`.

Le modèle est présenté en sept vues pour rester lisible :

| Vue | Contenu | Rendu |
|---|---|---|
| 1 | Modèle du domaine (entités et associations) | [`img/class-domain.svg`](img/class-domain.svg) |
| 2 | Énumérations | [`img/class-enums.svg`](img/class-enums.svg) |
| 3 | Services métier (inventaire, catalogue, comptes, audit, exécutions) | [`img/class-services.svg`](img/class-services.svg) |
| 4 | Prévision de la demande (`Forecaster` et implémentations) | [`img/class-forecasting.svg`](img/class-forecasting.svg) |
| 5 | Détection d'anomalies (`AnomalyDetector` et implémentations) | [`img/class-anomalies.svg`](img/class-anomalies.svg) |
| 6 | Classification, réapprovisionnement et orchestration Celery | [`img/class-analytics.svg`](img/class-analytics.svg) |
| 7 | Tableau de bord et rapports (sélecteurs, constructeurs, moteurs de rendu) | [`img/class-reports.svg`](img/class-reports.svg) |

Conventions :
- Les clés étrangères ne sont pas répétées comme attributs : elles apparaissent comme
  associations nommées, avec leurs multiplicités.
- Types Python : `str`, `int`, `Decimal` (montants et mesures), `bool`, `date`,
  `datetime`, `dict` (champ JSON), `time`.
- `«service»` désigne un module de fonctions de service (`services.py`) ;
  `«interface»` une classe abstraite (`abc.ABC`) ; `«dataclass»` un objet de transfert
  immuable (`@dataclass(frozen=True)`).

---

## 1. Modèle du domaine

<!-- diagram: class-domain -->
```mermaid
classDiagram
    direction TB

    class User {
        +int id
        +str email
        +str first_name
        +str last_name
        +str phone
        +Role role
        +bool is_active
        +datetime last_login
        +datetime date_joined
        +full_name() str
        +is_admin() bool
    }
    class Category {
        +int id
        +str name
        +str description
        +bool is_active
        +datetime created_at
        +datetime updated_at
    }
    class Supplier {
        +int id
        +str name
        +str contact_person
        +str phone
        +str email
        +str address
        +int lead_time_days
        +bool is_active
        +datetime created_at
        +datetime updated_at
    }
    class Product {
        +int id
        +str name
        +str reference
        +str description
        +Decimal unit_price
        +int quantity
        +int min_threshold
        +int lead_time_days
        +bool is_active
        +datetime created_at
        +datetime updated_at
        +stock_status() StockStatus
        +stock_value() Decimal
        +effective_lead_time_days() int
    }
    class StockMovement {
        +int id
        +MovementType movement_type
        +OutReason reason
        +int quantity
        +int quantity_after
        +datetime occurred_at
        +str comment
        +datetime created_at
        +is_demand() bool
    }
    class PurchaseOrder {
        +int id
        +str number
        +PurchaseOrderStatus status
        +datetime ordered_at
        +date expected_at
        +datetime received_at
        +datetime cancelled_at
        +str notes
        +datetime created_at
        +datetime updated_at
        +total_cost() Decimal
        +is_overdue() bool
        +derive_status() PurchaseOrderStatus
    }
    class PurchaseOrderLine {
        +int id
        +int quantity
        +int quantity_received
        +Decimal unit_cost
        +remaining_qty() int
        +line_total() Decimal
        +is_fully_received() bool
    }
    class Alert {
        +int id
        +AlertType type
        +str message
        +dict context
        +datetime created_at
        +datetime resolved_at
        +is_open() bool
    }
    class AnalyticsRun {
        +int id
        +AnalyticsModule module
        +RunStatus status
        +str celery_task_id
        +dict parameters
        +dict summary
        +str error
        +datetime created_at
        +datetime started_at
        +datetime finished_at
        +duration_seconds() float
    }
    class Forecast {
        +int id
        +str model_name
        +dict model_params
        +date period_start
        +int horizon
        +Decimal predicted_qty
        +Decimal lower
        +Decimal upper
        +int actual_qty
        +dict metrics
        +dict feature_importances
        +bool is_low_confidence
        +str explanation
        +datetime created_at
    }
    class Recommendation {
        +int id
        +Decimal avg_daily_demand
        +Decimal demand_std_daily
        +Decimal lead_time_mean_days
        +Decimal lead_time_std_days
        +Decimal service_level
        +int on_hand
        +int pending_qty
        +int inventory_position
        +Decimal days_of_cover
        +int safety_stock
        +int reorder_point
        +int eoq
        +int suggested_qty
        +date suggested_date
        +Priority priority
        +Decimal estimated_cost
        +bool within_budget
        +str budget_note
        +dict simulation
        +str rationale
        +RecommendationStatus status
        +datetime decided_at
        +str dismiss_reason
        +datetime created_at
    }
    class Anomaly {
        +int id
        +AnomalyKind kind
        +Decimal score
        +RiskLevel risk_level
        +str explanation
        +list contributing_factors
        +str fingerprint
        +datetime occurred_at
        +AnomalyStatus status
        +str review_comment
        +datetime reviewed_at
        +datetime detected_at
    }
    class ProductClassification {
        +int id
        +AbcClass abc_class
        +XyzClass xyz_class
        +DemandProfile demand_profile
        +int demand_qty
        +Decimal consumption_value
        +Decimal value_share
        +Decimal cumulative_share
        +Decimal cv
        +Decimal adi
        +Decimal cv2
        +AbcClass previous_abc_class
        +XyzClass previous_xyz_class
        +date period_start
        +date period_end
        +datetime created_at
        +cell() str
        +needs_attention() bool
        +class_changed() bool
    }
    class SystemSettings {
        <<singleton>>
        +str company_name
        +str currency
        +Decimal abc_threshold_a
        +Decimal abc_threshold_b
        +Decimal xyz_threshold_x
        +Decimal xyz_threshold_y
        +int classification_months
        +Decimal service_level_a
        +Decimal service_level_b
        +Decimal service_level_c
        +Decimal ordering_cost
        +Decimal holding_cost_rate
        +Decimal purchase_budget
        +int forecast_horizon_weeks
        +int simulation_months
        +Decimal anomaly_zscore_threshold
        +int anomaly_burst_count
        +int anomaly_burst_window_minutes
        +list~int~ working_days
        +time working_hours_start
        +time working_hours_end
        +Decimal anomaly_medium_threshold
        +Decimal anomaly_high_threshold
        +Decimal ensemble_weight_rules
        +Decimal ensemble_weight_iforest
        +Decimal ensemble_weight_lof
        +Decimal iforest_contamination
        +bool nightly_analytics_enabled
        +datetime updated_at
        +load()$ SystemSettings
        +service_level_for(abc: AbcClass) Decimal
    }
    class AuditLog {
        +int id
        +AuditAction action
        +str target_type
        +int target_id
        +str target_repr
        +dict changes
        +str ip
        +datetime created_at
    }

    Category "1" --> "0..*" Product : classe
    Supplier "1" --> "0..*" Product : fournit
    Product "1" --> "0..*" StockMovement : subit
    Supplier "0..1" --> "0..*" StockMovement : livre
    PurchaseOrderLine "0..1" --> "0..*" StockMovement : réceptionnée par
    User "1" --> "0..*" StockMovement : created_by
    Supplier "1" --> "0..*" PurchaseOrder : reçoit
    PurchaseOrder "1" *-- "1..*" PurchaseOrderLine : lines
    Product "1" --> "0..*" PurchaseOrderLine : commandé
    User "1" --> "0..*" PurchaseOrder : created_by
    Recommendation "0..1" --> "0..1" PurchaseOrderLine : devient
    Product "1" --> "0..*" Alert : déclenche
    User "0..1" --> "0..*" Alert : resolved_by
    AnalyticsRun "0..1" *-- "0..4" AnalyticsRun : parent
    User "0..1" --> "0..*" AnalyticsRun : triggered_by
    AnalyticsRun "1" *-- "0..*" Forecast
    AnalyticsRun "1" *-- "0..*" Recommendation
    AnalyticsRun "1" *-- "0..*" Anomaly
    AnalyticsRun "1" *-- "0..*" ProductClassification
    Product "1" --> "0..*" Forecast
    Product "1" --> "0..*" Recommendation
    Product "1" --> "0..*" Anomaly
    Product "1" --> "0..*" ProductClassification
    StockMovement "0..1" --> "0..*" Anomaly : movement
    User "0..1" --> "0..*" Anomaly : user
    StockMovement "0..*" -- "0..*" Anomaly : related_movements
    User "0..1" --> "0..*" Anomaly : reviewed_by
    User "0..1" --> "0..*" Recommendation : decided_by
    User "0..1" --> "0..*" AuditLog : actor
    User "0..1" --> "0..1" SystemSettings : updated_by
```

Règles portées par le modèle (détaillées dans `backend/CLAUDE.md`) :
- `Product.quantity` n'est modifié que par `record_movement` (vue 3).
- `StockMovement` est immuable ; une erreur se corrige par un `ADJUSTMENT` commenté.
- `Product.stock_status()` : `OUT` si `quantity == 0`, `LOW` si `0 < quantity <= min_threshold`, sinon `OK`. Valeur **calculée**, jamais stockée, sérialisée en minuscules (`ok`, `low`, `out`) comme le filtre `?stock_status=` de l'API.
- `ProductClassification.needs_attention()` : vrai pour les cellules `AY`, `AZ` et `BZ` (forte valeur, demande peu prévisible) — cahier §6.4 « produits nécessitant une surveillance particulière ».
- `Anomaly.user` : utilisateur à l'origine du ou des mouvements suspects (`NULL` pour une incohérence de stock sans auteur identifiable).
- `PurchaseOrder` porte plusieurs lignes ; **tous les produits d'une commande ont pour fournisseur principal celui de la commande** (`line.product.supplier == order.supplier`, contrôlé par le service → 400).
- `PurchaseOrder.derive_status()` : `CANCELLED` si annulée ; sinon `RECEIVED` si toutes les lignes sont entièrement reçues ; `PARTIALLY_RECEIVED` si au moins une unité est reçue ; sinon `PENDING`. Le statut stocké est recalculé par le service à chaque réception — jamais saisi.
- `received_at` = date de la réception qui complète la commande ; le délai fournisseur mesuré est `ordered_at → received_at`.
- `StockMovement.is_demand()` : `movement_type == OUT` et `reason in {SALE, INTERNAL_USE}`.

---

## 2. Énumérations

<!-- diagram: class-enums -->
```mermaid
classDiagram
    direction LR
    class Role {
        <<enumeration>>
        ADMIN
        MANAGER
    }
    class StockStatus {
        <<enumeration>>
        OK
        LOW
        OUT
    }
    class MovementType {
        <<enumeration>>
        IN
        OUT
        ADJUSTMENT
    }
    class OutReason {
        <<enumeration>>
        SALE
        INTERNAL_USE
        LOSS
        RETURN_TO_SUPPLIER
    }
    class PurchaseOrderStatus {
        <<enumeration>>
        PENDING
        PARTIALLY_RECEIVED
        RECEIVED
        CANCELLED
    }
    class AlertType {
        <<enumeration>>
        LOW_STOCK
        OUT_OF_STOCK
        CLASS_CHANGE
    }
    class AnalyticsModule {
        <<enumeration>>
        ABC_XYZ
        FORECAST
        REPLENISHMENT
        ANOMALIES
        ALL
    }
    class RunStatus {
        <<enumeration>>
        QUEUED
        RUNNING
        SUCCESS
        FAILED
    }
    class Priority {
        <<enumeration>>
        HIGH
        MEDIUM
        LOW
    }
    class RecommendationStatus {
        <<enumeration>>
        OPEN
        ORDERED
        DISMISSED
    }
    class AnomalyKind {
        <<enumeration>>
        LARGE_OUT
        BURST
        SUDDEN_VARIATION
        STOCK_INCONSISTENCY
        LARGE_ADJUSTMENT
        FREQUENT_ADJUSTMENTS
        LOSS_SPIKE
        OFF_HOURS
        ML_OUTLIER
    }
    class RiskLevel {
        <<enumeration>>
        LOW
        MEDIUM
        HIGH
    }
    class AnomalyStatus {
        <<enumeration>>
        NEW
        CONFIRMED
        JUSTIFIED
        FALSE_POSITIVE
    }
    class AbcClass {
        <<enumeration>>
        A
        B
        C
    }
    class XyzClass {
        <<enumeration>>
        X
        Y
        Z
    }
    class DemandProfile {
        <<enumeration>>
        SMOOTH
        ERRATIC
        INTERMITTENT
        LUMPY
        NO_DEMAND
    }
    class AuditAction {
        <<enumeration>>
        CREATE
        UPDATE
        ARCHIVE
        DELETE
        LOGIN
        LOGIN_FAILED
        LOGOUT
        PASSWORD_CHANGE
        STOCK_MOVEMENT
        PO_RECEIVE
        PO_CANCEL
        RECOMMENDATION_ORDER
        RECOMMENDATION_DISMISS
        ANOMALY_REVIEW
        ALERT_RESOLVE
        ANALYTICS_RUN
        SETTINGS_CHANGE
    }
```

Libellés français affichés par l'interface (fournis par l'API dans les champs `*_display`) :

| Énumération | Libellés |
|---|---|
| `Role` | Administrateur, Gestionnaire de stock |
| `StockStatus` | En stock, Stock faible, Rupture |
| `MovementType` | Entrée, Sortie, Ajustement |
| `OutReason` | Vente, Usage interne, Perte / casse, Retour fournisseur |
| `PurchaseOrderStatus` | En attente, Partiellement reçue, Reçue, Annulée |
| `AlertType` | Stock faible, Rupture de stock, Changement de classe |
| `RunStatus` | En file d'attente, En cours, Réussie, Échouée |
| `Priority` | Haute, Moyenne, Basse |
| `RecommendationStatus` | À traiter, Commandée, Ignorée |
| `RiskLevel` | Faible, Moyen, Élevé |
| `AnomalyStatus` | Nouvelle, Confirmée, Justifiée, Fausse alerte |
| `DemandProfile` | Régulière, Erratique, Intermittente, Sporadique, Aucune demande |

---

## 3. Services métier

Les vues (`views.py`) sont minces : elles valident avec un sérialiseur puis appellent un
service (écriture) ou un sélecteur (lecture complexe). Aucune logique métier dans les
sérialiseurs, les vues ou des signaux.

<!-- diagram: class-services -->
```mermaid
classDiagram
    direction TB

    class InventoryService {
        <<service>>
        +record_movement(product_id, movement_type, quantity, user, **details) StockMovement
        +create_purchase_order(supplier, lines, user, **details) PurchaseOrder
        +receive_purchase_order(order_id, line_quantities, received_at, user) list~StockMovement~
        +refresh_order_status(order) PurchaseOrderStatus
        +cancel_purchase_order(order_id, user, reason) PurchaseOrder
        +recompute_quantity(product) int
    }
    class AlertService {
        <<service>>
        +evaluate_stock_alerts(product) list~Alert~
        +raise_class_change_alert(classification) Alert
        +resolve_alert(alert_id, user) Alert
    }
    class CatalogService {
        <<service>>
        +create_category(data, user) Category
        +update_category(category, data, user) Category
        +create_supplier(data, user) Supplier
        +update_supplier(supplier, data, user) Supplier
        +create_product(data, user, initial_quantity) Product
        +update_product(product, data, user) Product
        +archive_or_delete(instance, user) DeletionResult
    }
    class SettingsService {
        <<service>>
        +update_settings(data, user) SystemSettings
    }
    class AccountService {
        <<service>>
        +create_user(data, actor) User
        +update_user(user, data, actor) User
        +deactivate_user(user, actor) User
        +set_password(user, password, actor) None
        +change_own_password(user, current, new) None
    }
    class AuditService {
        <<service>>
        +log(actor, action, target, changes, ip) AuditLog
        +diff(before, after) dict
    }
    class AnalyticsRunService {
        <<service>>
        +trigger_run(module, user, parameters) AnalyticsRun
        +mark_running(run) None
        +mark_success(run, summary) None
        +mark_failed(run, error) None
        +latest_successful(module) AnalyticsRun
    }
    class RecommendationService {
        <<service>>
        +create_orders_from_recommendations(items, user, expected_at, notes) list~PurchaseOrder~
        +dismiss(rec_id, user, reason) Recommendation
    }
    class AnomalyService {
        <<service>>
        +review(anomaly_id, status, comment, user) Anomaly
    }
    class DomainError {
        <<exception>>
        +str code
        +str message
    }
    class InsufficientStockError {
        <<exception>>
        +int available
        +int requested
    }
    class InvalidStateError {
        <<exception>>
    }
    class RunAlreadyActiveError {
        <<exception>>
        +int active_run_id
    }
    class ArchivedObjectError {
        <<exception>>
    }

    DomainError <|-- InsufficientStockError
    DomainError <|-- InvalidStateError
    DomainError <|-- RunAlreadyActiveError
    DomainError <|-- ArchivedObjectError

    InventoryService ..> AlertService : réévalue les alertes
    InventoryService ..> AuditService : journalise
    InventoryService ..> InsufficientStockError : lève
    InventoryService ..> InvalidStateError : lève
    InventoryService ..> ArchivedObjectError : lève
    RecommendationService ..> InventoryService : create_purchase_order
    RecommendationService ..> AuditService
    AnomalyService ..> AuditService
    CatalogService ..> AuditService
    CatalogService ..> InventoryService : stock initial (ADJUSTMENT)
    SettingsService ..> AuditService
    AccountService ..> AuditService
    AnalyticsRunService ..> RunAlreadyActiveError : lève
    AnalyticsRunService ..> AuditService
```

Signatures complètes des services centraux (arguments nommés) :

| Service | Paramètres |
|---|---|
| `record_movement` | `product_id: int`, `movement_type: MovementType`, `quantity: int`, `user: User`, `occurred_at: datetime`, `reason: OutReason \| None`, `supplier_id: int \| None`, `purchase_order_line: PurchaseOrderLine \| None`, `comment: str = ""` → `StockMovement` |
| `create_purchase_order` | `supplier: Supplier`, `lines: list[OrderLineInput]` (chacune `product`, `quantity`, `unit_cost`, `recommendation \| None`), `user: User`, `expected_at: date \| None`, `notes: str = ""` → `PurchaseOrder` ; refuse (400) un produit dont le fournisseur principal n'est pas `supplier` ou un produit présent deux fois |
| `receive_purchase_order` | `order_id: int`, `line_quantities: dict[int, int]` (ligne → quantité reçue, partielle autorisée), `received_at: datetime`, `user: User`, `comment: str = ""` → `list[StockMovement]` ; un mouvement `IN` par ligne reçue, puis `refresh_order_status` |
| `create_orders_from_recommendations` | `items: list[RecommendationOrderItem]` (chacun `recommendation_id`, `quantity \| None`, `unit_cost \| None`), `user: User`, `expected_at: date \| None`, `notes: str = ""` → `list[PurchaseOrder]` ; regroupe par fournisseur principal du produit : **une commande par fournisseur, une ligne par recommandation**, recommandations passées à `ORDERED`, le tout dans une transaction |

Le gestionnaire d'exceptions DRF convertit `DomainError` en réponse au format d'erreur
standard : `InsufficientStockError`, `InvalidStateError`, `RunAlreadyActiveError` et
`ArchivedObjectError` → **409 Conflict** (`type = "conflict"`).

---

## 4. Prévision de la demande

Toutes les stratégies implémentent l'interface `Forecaster` ; `ModelSelector` les met
en concurrence par backtest à origine glissante (aucun découpage aléatoire) et ne garde
un modèle que s'il bat la référence naïve sur la WAPE.

<!-- diagram: class-forecasting -->
```mermaid
classDiagram
    direction TB

    class Forecaster {
        <<interface>>
        +str name
        +fit(y: Series, X: DataFrame) Forecaster
        +predict(horizon: int, X_future: DataFrame) ndarray
        +get_params() dict
    }
    class NaiveForecaster {
        +name = "naive"
    }
    class SeasonalNaiveForecaster {
        +name = "seasonal_naive"
        +int season_length = 52
    }
    class MovingAverageForecaster {
        +name = "moving_average"
        +int window
    }
    class SimpleExpSmoothingForecaster {
        +name = "ses"
        +float alpha
    }
    class HoltForecaster {
        +name = "holt"
        +float alpha
        +float beta
    }
    class CrostonForecaster {
        +name = "croston"
        +float alpha
    }
    class SbaForecaster {
        +name = "croston_sba"
    }
    class SklearnForecaster {
        <<abstract>>
        +BaseEstimator estimator
        +FeatureBuilder features
        +feature_importances() dict
    }
    class RidgeForecaster {
        +name = "ridge"
        +float alpha
    }
    class RandomForestForecaster {
        +name = "random_forest"
        +int n_estimators
        +int max_depth
    }
    class HistGradientBoostingForecaster {
        +name = "hist_gradient_boosting"
        +float learning_rate
        +int max_leaf_nodes
    }
    class GlobalForecaster {
        +name = "global_hgb"
        +fit_panel(panel: DataFrame, product_features: DataFrame) GlobalForecaster
        +for_product(product_id: int) Forecaster
    }
    class FeatureBuilder {
        +list~int~ lags
        +list~int~ rolling_windows
        +build(y: Series, unit_price: Series) DataFrame
        +build_future(y: Series, horizon: int) DataFrame
    }
    class RollingOriginSplitter {
        +int n_splits
        +int test_size
        +split(y: Series) Iterator
    }
    class ModelSelector {
        +candidates_for(profile: DemandProfile, n_weeks: int) list~Forecaster~
        +backtest(model: Forecaster, y: Series) BacktestResult
        +tune(model: Forecaster, grid: dict, y: Series) Forecaster
        +select(y: Series, profile: DemandProfile) SelectionResult
    }
    class BacktestResult {
        <<dataclass>>
        +str model_name
        +float mae
        +float rmse
        +float wape
        +float bias
        +ndarray residuals
    }
    class SelectionResult {
        <<dataclass>>
        +Forecaster model
        +BacktestResult best
        +list~BacktestResult~ candidates
        +bool baseline_fallback
        +str reason_fr
    }
    class ForecastResult {
        <<dataclass>>
        +int product_id
        +str model_name
        +dict model_params
        +list~date~ period_starts
        +ndarray predicted
        +ndarray lower
        +ndarray upper
        +dict metrics
        +dict feature_importances
        +bool is_low_confidence
        +str explanation
    }
    class ForecastingPipeline {
        +run(weekly_demand: DataFrame, classifications: DataFrame, horizon: int) list~ForecastResult~
        +prediction_interval(residuals: ndarray, point: ndarray) tuple
    }

    Forecaster <|.. NaiveForecaster
    Forecaster <|.. SeasonalNaiveForecaster
    Forecaster <|.. MovingAverageForecaster
    Forecaster <|.. SimpleExpSmoothingForecaster
    Forecaster <|.. HoltForecaster
    Forecaster <|.. CrostonForecaster
    CrostonForecaster <|-- SbaForecaster
    Forecaster <|.. SklearnForecaster
    SklearnForecaster <|-- RidgeForecaster
    SklearnForecaster <|-- RandomForestForecaster
    SklearnForecaster <|-- HistGradientBoostingForecaster
    Forecaster <|.. GlobalForecaster
    SklearnForecaster o-- FeatureBuilder
    GlobalForecaster o-- FeatureBuilder
    ModelSelector o-- RollingOriginSplitter
    ModelSelector ..> Forecaster : met en concurrence
    ModelSelector ..> BacktestResult : produit
    ModelSelector ..> SelectionResult : produit
    ForecastingPipeline o-- ModelSelector
    ForecastingPipeline o-- GlobalForecaster : historiques courts
    ForecastingPipeline ..> ForecastResult : produit
```

Choix des candidats selon le profil de demande (`DemandProfile`) :

| Profil | Candidats |
|---|---|
| `SMOOTH`, `ERRATIC` | naive, seasonal_naive (≥ 104 semaines), moving_average, ses, holt, ridge, random_forest, hist_gradient_boosting, global_hgb |
| `INTERMITTENT`, `LUMPY` | naive, moving_average, croston, croston_sba, global_hgb |
| `NO_DEMAND` | aucune prévision de modèle : prévision nulle, explication « aucune demande sur la période » |
| < 8 semaines d'historique | global_hgb seul, `is_low_confidence = true` |

---

## 5. Détection d'anomalies

<!-- diagram: class-anomalies -->
```mermaid
classDiagram
    direction TB

    class AnomalyDetector {
        <<interface>>
        +str name
        +fit(features: DataFrame) AnomalyDetector
        +score(features: DataFrame) Series
    }
    class RuleDetector {
        <<abstract>>
        +AnomalyKind kind
        +explain(row: Series) str
    }
    class LargeOutDetector {
        +kind = LARGE_OUT
        +float z_threshold = 3.5
    }
    class BurstDetector {
        +kind = BURST
        +int min_count = 5
        +int window_minutes = 60
    }
    class SuddenVariationDetector {
        +kind = SUDDEN_VARIATION
        +float z_threshold
    }
    class StockInconsistencyDetector {
        +kind = STOCK_INCONSISTENCY
    }
    class AdjustmentDetector {
        +kinds = LARGE_ADJUSTMENT, FREQUENT_ADJUSTMENTS
        +float z_threshold
        +int max_per_month
    }
    class LossSpikeDetector {
        +kind = LOSS_SPIKE
        +float z_threshold
    }
    class OffHoursDetector {
        +kind = OFF_HOURS
        +set~int~ working_days
        +time start
        +time end
    }
    class MLDetector {
        <<abstract>>
        +BaseEstimator model
        +StandardScaler scaler
        +normalize(raw: ndarray) Series
        +top_features(row: Series, n: int) list
    }
    class IsolationForestDetector {
        +name = "isolation_forest"
        +float contamination
    }
    class LocalOutlierFactorDetector {
        +name = "local_outlier_factor"
        +int n_neighbors
        +bool novelty = True
    }
    class MovementFeatureBuilder {
        +build(movements: DataFrame, exclusions: set) DataFrame
    }
    class AnomalyEnsemble {
        +list~RuleDetector~ rules
        +list~MLDetector~ ml
        +dict weights
        +float medium_threshold
        +float high_threshold
        +detect(movements: DataFrame, stock: DataFrame) list~AnomalyCandidate~
        +risk_level(score: float) RiskLevel
    }
    class AnomalyCandidate {
        <<dataclass>>
        +int product_id
        +int movement_id
        +list~int~ related_movement_ids
        +int user_id
        +AnomalyKind kind
        +float score
        +RiskLevel risk_level
        +list contributing_factors
        +str explanation
        +str fingerprint
        +datetime occurred_at
    }

    AnomalyDetector <|.. RuleDetector
    AnomalyDetector <|.. MLDetector
    RuleDetector <|-- LargeOutDetector
    RuleDetector <|-- BurstDetector
    RuleDetector <|-- SuddenVariationDetector
    RuleDetector <|-- StockInconsistencyDetector
    RuleDetector <|-- AdjustmentDetector
    RuleDetector <|-- LossSpikeDetector
    RuleDetector <|-- OffHoursDetector
    MLDetector <|-- IsolationForestDetector
    MLDetector <|-- LocalOutlierFactorDetector
    AnomalyEnsemble o-- "7" RuleDetector
    AnomalyEnsemble o-- "2" MLDetector
    AnomalyEnsemble ..> MovementFeatureBuilder : utilise
    AnomalyEnsemble ..> AnomalyCandidate : produit
```

- Score d'ensemble = `w_rules × max(score des règles déclenchées) + w_iforest × score_iforest + w_lof × score_lof`, chaque score étant normalisé entre 0 et 1 ; les poids et seuils viennent de `SystemSettings`.
- Les mouvements dont une anomalie a été marquée `JUSTIFIED` ou `FALSE_POSITIVE` sont exclus de l'entraînement ML suivant ; l'empreinte (`fingerprint`) empêche de signaler à nouveau la même anomalie.
- Variables ML : quantité / médiane du produit, heure, jour de semaine, minutes depuis le mouvement précédent du produit, motif, part des mouvements de l'utilisateur, écart au comportement habituel de l'utilisateur.

---

## 6. Classification, réapprovisionnement et orchestration

<!-- diagram: class-analytics -->
```mermaid
classDiagram
    direction TB

    class DemandDataLoader {
        <<data.py>>
        +weekly_demand(start: date, end: date) DataFrame
        +monthly_demand(start: date, end: date) DataFrame
        +movements(start: datetime, end: datetime) DataFrame
        +stock_snapshot() DataFrame
        +pending_orders() DataFrame
        +lead_time_history() DataFrame
        +products() DataFrame
        +reviewed_exclusions() set
    }
    class AbcXyzClassifier {
        +Decimal threshold_a
        +Decimal threshold_b
        +Decimal threshold_x
        +Decimal threshold_y
        +classify(monthly_demand: DataFrame, prices: Series) DataFrame
        +demand_profile(adi: float, cv2: float) DemandProfile
        +advice(abc: AbcClass, xyz: XyzClass) str
    }
    class ReplenishmentInputs {
        <<dataclass>>
        +int product_id
        +float avg_daily_demand
        +float demand_std_daily
        +float lead_time_mean_days
        +float lead_time_std_days
        +float service_level
        +int on_hand
        +int pending_qty
        +Decimal unit_price
        +AbcClass abc_class
    }
    class ReplenishmentOptimizer {
        +Decimal ordering_cost
        +Decimal holding_cost_rate
        +safety_stock(inputs: ReplenishmentInputs) int
        +reorder_point(inputs: ReplenishmentInputs) int
        +eoq(inputs: ReplenishmentInputs) int
        +compute(inputs: ReplenishmentInputs, today: date) ReplenishmentResult
        +apply_budget(results: list, budget: Decimal) list~ReplenishmentResult~
    }
    class ReplenishmentResult {
        <<dataclass>>
        +int product_id
        +int safety_stock
        +int reorder_point
        +int eoq
        +int inventory_position
        +float days_of_cover
        +int suggested_qty
        +date suggested_date
        +Priority priority
        +Decimal estimated_cost
        +bool within_budget
        +str rationale
    }
    class PolicySimulator {
        +simulate(daily_demand: Series, lead_times: Series, reorder_point: int, order_qty: int, initial_stock: int) SimulationResult
        +compare(recommended: SimulationResult, current: SimulationResult) dict
    }
    class SimulationResult {
        <<dataclass>>
        +int stockout_days
        +float fill_rate
        +Decimal avg_stock_value
        +Decimal holding_cost
        +Decimal ordering_cost
        +list daily_stock
    }
    class AnalyticsTasks {
        <<Celery>>
        +run_abc_xyz(run_id: int) int
        +run_forecasts(run_id: int) int
        +run_replenishment(run_id: int) int
        +run_anomalies(run_id: int) int
        +run_all(run_id: int) None
        +nightly_analytics() None
        +backfill_forecast_actuals() int
    }
    class ResultWriter {
        <<data.py>>
        +save_classifications(run: AnalyticsRun, df: DataFrame) int
        +save_forecasts(run: AnalyticsRun, results: list) int
        +save_recommendations(run: AnalyticsRun, results: list) int
        +save_anomalies(run: AnalyticsRun, candidates: list) int
    }

    AnalyticsTasks ..> AnalyticsRunService : statut de l'exécution
    AnalyticsTasks ..> DemandDataLoader : lit
    AnalyticsTasks ..> AbcXyzClassifier : étape 1
    AnalyticsTasks ..> ForecastingPipeline : étape 2
    AnalyticsTasks ..> ReplenishmentOptimizer : étape 3
    AnalyticsTasks ..> AnomalyEnsemble : étape 4
    AnalyticsTasks ..> ResultWriter : écrit
    ResultWriter ..> AlertService : changement de classe A
    ReplenishmentOptimizer ..> ReplenishmentInputs : consomme
    ReplenishmentOptimizer ..> ReplenishmentResult : produit
    ReplenishmentOptimizer o-- PolicySimulator
    PolicySimulator ..> SimulationResult : produit
```

Seules `DemandDataLoader` et `ResultWriter` (module `analytics/services/data.py`)
accèdent à l'ORM ; toutes les fonctions de calcul prennent et rendent des
`DataFrame` pandas ou des dataclasses, ce qui les rend testables sur de petits jeux de
données construits à la main.

---

## 7. Tableau de bord et rapports

Les sélecteurs (`selectors.py`) regroupent les lectures agrégées ; les rapports séparent
la **construction des données** (`ReportBuilder`, données brutes) du **rendu**
(`ReportRenderer`, JSON / PDF / Excel), ce qui garantit que l'aperçu de l'interface et le
fichier téléchargé contiennent exactement les mêmes lignes.

<!-- diagram: class-reports -->
```mermaid
classDiagram
    direction TB

    class DashboardSelectors {
        <<selectors>>
        +summary(today: date) DashboardSummary
        +movements_chart(period: str) list~ChartPoint~
        +top_products(order: str, days: int, limit: int) list~TopProduct~
    }
    class NotificationSelectors {
        <<selectors>>
        +summary(user: User) NotificationSummary
    }
    class ReportBuilder {
        <<interface>>
        +str slug
        +str title
        +build(filters: ReportFilters) ReportData
    }
    class StockStateReport {
        +slug = "stock-state"
    }
    class ProductPerformanceReport {
        +slug = "product-performance"
    }
    class MovementHistoryReport {
        +slug = "movements"
    }
    class ReportFilters {
        <<dataclass>>
        +date date_from
        +date date_to
        +int category_id
        +int supplier_id
        +str stock_status
        +AbcClass abc_class
        +dict extra
    }
    class ReportData {
        <<dataclass>>
        +str title
        +str company_name
        +str currency
        +datetime generated_at
        +dict filters
        +tuple period
        +dict totals
        +list~ReportColumn~ columns
        +list~dict~ rows
        +list~ReportChart~ charts
    }
    class ReportColumn {
        <<dataclass>>
        +str key
        +str label
        +str kind
    }
    class ReportChart {
        <<dataclass>>
        +str title
        +str kind
        +dict series
    }
    class ReportRenderer {
        <<interface>>
        +str format
        +str media_type
        +render(data: ReportData) bytes
    }
    class JsonReportRenderer {
        +format = "json"
    }
    class PdfReportRenderer {
        +format = "pdf"
        +draw_header(canvas, data) None
        +draw_table(rows, columns) None
        +draw_chart(chart: ReportChart) None
    }
    class XlsxReportRenderer {
        +format = "xlsx"
        +write_sheet(workbook, title, columns, rows) None
    }

    ReportBuilder <|.. StockStateReport
    ReportBuilder <|.. ProductPerformanceReport
    ReportBuilder <|.. MovementHistoryReport
    ReportBuilder ..> ReportFilters : consomme
    ReportBuilder ..> ReportData : produit
    ReportData *-- "1..*" ReportColumn
    ReportData *-- "0..*" ReportChart
    ReportRenderer <|.. JsonReportRenderer
    ReportRenderer <|.. PdfReportRenderer
    ReportRenderer <|.. XlsxReportRenderer
    ReportRenderer ..> ReportData : rend
    PdfReportRenderer ..> ReportChart : Matplotlib
```

- `PdfReportRenderer` (ReportLab) : en-tête avec `company_name`, titre, période et date de génération ; tableaux ; graphiques Matplotlib ; numéros de page.
- `XlsxReportRenderer` (openpyxl) : une feuille par section, ligne d'en-tête stylée et figée, filtre automatique, formats nombre / date, largeurs de colonnes adaptées.
- La vue choisit le moteur de rendu selon `?format=` (`json`, `pdf`, `xlsx`) ; un format inconnu renvoie **400**.
