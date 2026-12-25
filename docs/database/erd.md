# Modèle de base de données — SmartStock

> Livrable n° 3 du cahier des charges (§11) — « Modèle de base de données ».
> SGBD : **PostgreSQL 16**. ORM : Django 5.2. Les noms de tables suivent la convention
> Django `<app>_<modèle>` ; les noms de modèles (`Product`, `StockMovement`…) sont ceux
> utilisés dans le diagramme de classes (`docs/uml/class-diagram.md`) et dans l'API
> (`docs/api/endpoints.md`).

Rendu SVG : [`img/erd.svg`](img/erd.svg).

---

## 1. Diagramme entité-association

Légende des cardinalités (notation « crow's foot ») : `||` exactement un, `o|` zéro ou un,
`o{` zéro ou plusieurs, `|{` un ou plusieurs.

<!-- diagram: erd -->
```mermaid
erDiagram
    User ||--o{ StockMovement : "enregistre (created_by)"
    User ||--o{ PurchaseOrder : "crée (created_by)"
    User |o--o{ AnalyticsRun : "déclenche (triggered_by)"
    User |o--o{ Anomaly : "examine (reviewed_by)"
    User |o--o{ Anomaly : "est impliqué (user)"
    User |o--o{ Recommendation : "décide (decided_by)"
    User |o--o{ Alert : "clôture (resolved_by)"
    User |o--o{ AuditLog : "agit (actor)"
    User |o--o{ SystemSettings : "modifie (updated_by)"

    Category ||--o{ Product : "classe"
    Supplier ||--o{ Product : "fournit"
    Supplier ||--o{ PurchaseOrder : "reçoit"
    Supplier |o--o{ StockMovement : "livre (entrées)"

    Product ||--o{ StockMovement : "subit"
    Product ||--o{ PurchaseOrderLine : "est commandé"
    Product ||--o{ Alert : "déclenche"
    Product ||--o{ Forecast : "est prévu"
    Product ||--o{ Recommendation : "est recommandé"
    Product ||--o{ Anomaly : "concerne"
    Product ||--o{ ProductClassification : "est classé"

    PurchaseOrder ||--|{ PurchaseOrderLine : "contient"
    PurchaseOrderLine |o--o{ StockMovement : "est réceptionnée par"
    Recommendation |o--o| PurchaseOrderLine : "devient"

    AnalyticsRun |o--o{ AnalyticsRun : "parent (chaîne ALL)"
    AnalyticsRun ||--o{ Forecast : "produit"
    AnalyticsRun ||--o{ Recommendation : "produit"
    AnalyticsRun ||--o{ Anomaly : "produit"
    AnalyticsRun ||--o{ ProductClassification : "produit"

    StockMovement |o--o{ Anomaly : "mouvement principal"
    Anomaly }o--o{ StockMovement : "mouvements liés (related_movements)"

    User {
        bigint id PK
        varchar email UK "identifiant de connexion"
        varchar password "hash PBKDF2"
        varchar first_name
        varchar last_name
        varchar phone
        varchar role "ADMIN | MANAGER"
        boolean is_active
        boolean is_staff
        boolean is_superuser
        timestamptz last_login
        timestamptz date_joined
    }
    Category {
        bigint id PK
        varchar name UK
        text description
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }
    Supplier {
        bigint id PK
        varchar name UK
        varchar contact_person
        varchar phone
        varchar email
        text address
        smallint lead_time_days "délai par défaut"
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }
    Product {
        bigint id PK
        varchar name
        varchar reference UK
        text description
        bigint category_id FK
        bigint supplier_id FK
        numeric unit_price "12,2"
        integer quantity "CHECK >= 0"
        integer min_threshold
        smallint lead_time_days "surcharge optionnelle"
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }
    StockMovement {
        bigint id PK
        bigint product_id FK
        varchar movement_type "IN | OUT | ADJUSTMENT"
        varchar reason "OUT uniquement"
        integer quantity "delta signé si ADJUSTMENT"
        integer quantity_after
        timestamptz occurred_at
        bigint supplier_id FK "IN uniquement"
        bigint purchase_order_line_id FK "IN uniquement"
        bigint created_by_id FK
        text comment
        timestamptz created_at
    }
    PurchaseOrder {
        bigint id PK
        varchar number UK "CMD-AAAA-NNNN"
        bigint supplier_id FK
        varchar status "PENDING | PARTIALLY_RECEIVED | RECEIVED | CANCELLED"
        timestamptz ordered_at
        date expected_at
        timestamptz received_at
        timestamptz cancelled_at
        bigint created_by_id FK
        text notes
        timestamptz created_at
        timestamptz updated_at
    }
    PurchaseOrderLine {
        bigint id PK
        bigint order_id FK
        bigint product_id FK
        integer quantity "> 0"
        integer quantity_received "0..quantity"
        numeric unit_cost "12,2"
        bigint recommendation_id FK,UK
    }
    Alert {
        bigint id PK
        bigint product_id FK
        varchar type "LOW_STOCK | OUT_OF_STOCK | CLASS_CHANGE"
        varchar message
        jsonb context
        timestamptz created_at
        timestamptz resolved_at
        bigint resolved_by_id FK
    }
    AnalyticsRun {
        bigint id PK
        bigint parent_id FK
        varchar module "ABC_XYZ | FORECAST | REPLENISHMENT | ANOMALIES | ALL"
        varchar status "QUEUED | RUNNING | SUCCESS | FAILED"
        bigint triggered_by_id FK "NULL = planification"
        varchar celery_task_id
        jsonb parameters
        jsonb summary
        text error
        timestamptz created_at
        timestamptz started_at
        timestamptz finished_at
    }
    Forecast {
        bigint id PK
        bigint run_id FK
        bigint product_id FK
        varchar model_name
        jsonb model_params
        date period_start "lundi de la semaine"
        smallint horizon "1..12"
        numeric predicted_qty
        numeric lower
        numeric upper
        integer actual_qty
        jsonb metrics
        jsonb feature_importances
        jsonb trend
        jsonb seasonality
        boolean is_low_confidence
        text explanation
        timestamptz created_at
    }
    Recommendation {
        bigint id PK
        bigint run_id FK
        bigint product_id FK
        numeric avg_daily_demand
        numeric demand_std_daily
        numeric lead_time_mean_days
        numeric lead_time_std_days
        numeric service_level
        integer on_hand
        integer pending_qty
        integer inventory_position
        numeric days_of_cover
        integer safety_stock
        integer reorder_point
        integer eoq
        integer suggested_qty
        date suggested_date
        varchar priority "HIGH | MEDIUM | LOW"
        numeric estimated_cost
        boolean within_budget
        text budget_note
        jsonb simulation
        text rationale
        varchar status "OPEN | ORDERED | DISMISSED"
        bigint decided_by_id FK
        timestamptz decided_at
        text dismiss_reason
        timestamptz created_at
    }
    Anomaly {
        bigint id PK
        bigint run_id FK
        bigint product_id FK
        bigint movement_id FK
        bigint user_id FK
        varchar kind
        numeric score "0..1"
        varchar risk_level "LOW | MEDIUM | HIGH"
        text explanation
        jsonb contributing_factors
        varchar fingerprint UK
        timestamptz occurred_at
        varchar status "NEW | CONFIRMED | JUSTIFIED | FALSE_POSITIVE"
        text review_comment
        bigint reviewed_by_id FK
        timestamptz reviewed_at
        timestamptz detected_at
    }
    ProductClassification {
        bigint id PK
        bigint run_id FK
        bigint product_id FK
        char abc_class "A | B | C"
        char xyz_class "X | Y | Z"
        varchar demand_profile
        integer demand_qty
        numeric consumption_value
        numeric value_share
        numeric cumulative_share
        numeric cv
        numeric adi
        numeric cv2
        char previous_abc_class
        char previous_xyz_class
        varchar explanation
        date period_start
        date period_end
        timestamptz created_at
    }
    SystemSettings {
        smallint id PK "toujours 1"
        varchar company_name
        varchar currency
        jsonb parameters "voir tableau 2.14"
        bigint updated_by_id FK
        timestamptz updated_at
    }
    AuditLog {
        bigint id PK
        bigint actor_id FK
        varchar action
        varchar target_type
        bigint target_id
        varchar target_repr
        jsonb changes
        inet ip
        timestamptz created_at
    }
```

> `SystemSettings` est représenté de façon condensée dans le diagramme (un attribut
> `parameters`) pour rester lisible ; en base, chaque paramètre est **une colonne typée**
> (tableau 2.14).

### 1.1 Vue partielle — gestion opérationnelle

Mêmes entités et cardinalités, limitées aux clés, pour la lecture dans le rapport.
Rendu : [`img/erd-operations.svg`](img/erd-operations.svg).

<!-- diagram: erd-operations -->
```mermaid
erDiagram
    Category ||--o{ Product : "classe"
    Supplier ||--o{ Product : "fournit"
    Supplier ||--o{ PurchaseOrder : "reçoit"
    Supplier |o--o{ StockMovement : "livre (entrées)"
    Product ||--o{ StockMovement : "subit"
    Product ||--o{ PurchaseOrderLine : "est commandé"
    Product ||--o{ Alert : "déclenche"
    PurchaseOrder ||--|{ PurchaseOrderLine : "contient"
    PurchaseOrderLine |o--o{ StockMovement : "est réceptionnée par"
    User ||--o{ StockMovement : "enregistre"
    User ||--o{ PurchaseOrder : "crée"
    User |o--o{ Alert : "clôture"
    User |o--o{ AuditLog : "agit"

    Category {
        bigint id PK
        varchar name UK
    }
    Supplier {
        bigint id PK
        varchar name UK
        smallint lead_time_days
    }
    Product {
        bigint id PK
        varchar reference UK
        bigint category_id FK
        bigint supplier_id FK
        integer quantity
        integer min_threshold
    }
    StockMovement {
        bigint id PK
        bigint product_id FK
        bigint supplier_id FK
        bigint purchase_order_line_id FK
        bigint created_by_id FK
        varchar movement_type
        integer quantity
        integer quantity_after
    }
    PurchaseOrder {
        bigint id PK
        varchar number UK
        bigint supplier_id FK
        bigint created_by_id FK
        varchar status
    }
    PurchaseOrderLine {
        bigint id PK
        bigint order_id FK
        bigint product_id FK
        integer quantity
        integer quantity_received
    }
    Alert {
        bigint id PK
        bigint product_id FK
        bigint resolved_by_id FK
        varchar type
    }
    User {
        bigint id PK
        varchar email UK
        varchar role
    }
    AuditLog {
        bigint id PK
        bigint actor_id FK
        varchar action
    }
```

### 1.2 Vue partielle — module d'analyse

Rendu : [`img/erd-analytics.svg`](img/erd-analytics.svg).

<!-- diagram: erd-analytics -->
```mermaid
erDiagram
    AnalyticsRun |o--o{ AnalyticsRun : "parent (chaîne ALL)"
    AnalyticsRun ||--o{ ProductClassification : "produit"
    AnalyticsRun ||--o{ Forecast : "produit"
    AnalyticsRun ||--o{ Recommendation : "produit"
    AnalyticsRun ||--o{ Anomaly : "produit"
    Product ||--o{ ProductClassification : "est classé"
    Product ||--o{ Forecast : "est prévu"
    Product ||--o{ Recommendation : "est recommandé"
    Product ||--o{ Anomaly : "concerne"
    Recommendation |o--o| PurchaseOrderLine : "devient"
    StockMovement |o--o{ Anomaly : "mouvement principal"
    Anomaly }o--o{ StockMovement : "mouvements liés"
    User |o--o{ AnalyticsRun : "déclenche"
    User |o--o{ Anomaly : "examine"

    AnalyticsRun {
        bigint id PK
        bigint parent_id FK
        bigint triggered_by_id FK
        varchar module
        varchar status
    }
    ProductClassification {
        bigint id PK
        bigint run_id FK
        bigint product_id FK
        char abc_class
        char xyz_class
    }
    Forecast {
        bigint id PK
        bigint run_id FK
        bigint product_id FK
        date period_start
        numeric predicted_qty
    }
    Recommendation {
        bigint id PK
        bigint run_id FK
        bigint product_id FK
        integer suggested_qty
        varchar status
    }
    Anomaly {
        bigint id PK
        bigint run_id FK
        bigint product_id FK
        bigint movement_id FK
        bigint reviewed_by_id FK
        varchar risk_level
        varchar status
    }
    PurchaseOrderLine {
        bigint id PK
        bigint recommendation_id FK, UK
    }
    Product {
        bigint id PK
    }
    StockMovement {
        bigint id PK
    }
    User {
        bigint id PK
    }
```

---

## 2. Description des tables

Conventions communes à toutes les tables :

- `id` : `bigint` généré (`GENERATED BY DEFAULT AS IDENTITY`, `BigAutoField` Django).
- Montants : `numeric(12,2)` (jamais de `float`). Devise : celle de `SystemSettings.currency` (MRU par défaut).
- Quantités : `integer` avec `CHECK (… >= 0)` (`PositiveIntegerField`), sauf le delta signé des ajustements.
- Horodatages : `timestamptz` stockés en UTC ; fuseau d'affichage `Africa/Nouakchott`.
- Chaînes facultatives : `NOT NULL DEFAULT ''` (convention Django), jamais `NULL`.
- Toute clé étrangère est indexée (index créé automatiquement par Django).
- Colonne **Contrainte / index** : `PK` clé primaire, `FK→t (règle)` clé étrangère et sa règle `ON DELETE`, `UQ` unicité, `CK` contrainte de vérification, `IX` index.

### 2.1 `User` — table `accounts_user`

Utilisateur authentifié (cahier §9 « Utilisateur »). Modèle personnalisé (`AUTH_USER_MODEL = "accounts.User"`), sous-classe d'`AbstractUser` sans `username`.

| Colonne | Type | Null | Défaut | Contrainte / index | Description |
|---|---|:-:|---|---|---|
| id | bigint | non | identity | PK | Identifiant |
| email | varchar(254) | non | — | UQ `user_email_ci_unique` sur `lower(email)` | Identifiant de connexion (`USERNAME_FIELD`) |
| password | varchar(128) | non | — | — | Hash du mot de passe (PBKDF2, validateurs Django) |
| first_name | varchar(150) | non | `''` | — | Prénom |
| last_name | varchar(150) | non | `''` | — | Nom |
| phone | varchar(20) | non | `''` | — | Téléphone (format `+222XXXXXXXX`, validé par le sérialiseur) |
| role | varchar(10) | non | `'MANAGER'` | CK `user_role_valid` : `role IN ('ADMIN','MANAGER')` | Rôle applicatif |
| is_active | boolean | non | `true` | IX | `false` = compte désactivé (« suppression ») |
| is_staff | boolean | non | `false` | — | Accès à l'admin Django (réservé à l'exploitation) |
| is_superuser | boolean | non | `false` | — | Super-utilisateur Django |
| last_login | timestamptz | oui | `NULL` | — | Dernière connexion |
| date_joined | timestamptz | non | `now()` | — | Création du compte |

Tables techniques associées : `accounts_user_groups`, `accounts_user_user_permissions` (héritées de `PermissionsMixin`, non utilisées par l'API) ; `token_blacklist_outstandingtoken` et `token_blacklist_blacklistedtoken` (SimpleJWT, révocation des jetons de rafraîchissement).

### 2.2 `Category` — table `catalog_category`

| Colonne | Type | Null | Défaut | Contrainte / index | Description |
|---|---|:-:|---|---|---|
| id | bigint | non | identity | PK | Identifiant |
| name | varchar(100) | non | — | UQ `category_name_ci_unique` sur `lower(name)` | Nom de la catégorie |
| description | text | non | `''` | — | Description |
| is_active | boolean | non | `true` | IX | `false` = archivée |
| created_at | timestamptz | non | `now()` | — | Création |
| updated_at | timestamptz | non | `now()` | — | Dernière modification |

### 2.3 `Supplier` — table `catalog_supplier`

| Colonne | Type | Null | Défaut | Contrainte / index | Description |
|---|---|:-:|---|---|---|
| id | bigint | non | identity | PK | Identifiant |
| name | varchar(200) | non | — | UQ `supplier_name_ci_unique` sur `lower(name)` | Raison sociale |
| contact_person | varchar(150) | non | `''` | — | Interlocuteur |
| phone | varchar(20) | non | `''` | — | Téléphone (`+222…`) |
| email | varchar(254) | non | `''` | — | Email |
| address | text | non | `''` | — | Adresse |
| lead_time_days | smallint | non | `7` | CK `supplier_lead_time_range` : `lead_time_days BETWEEN 1 AND 365` | Délai de livraison déclaré (jours), repli quand l'historique des commandes est trop court |
| is_active | boolean | non | `true` | IX | `false` = archivé |
| created_at | timestamptz | non | `now()` | — | Création |
| updated_at | timestamptz | non | `now()` | — | Dernière modification |

### 2.4 `Product` — table `catalog_product`

Attributs exigés par le cahier §5.2 : identifiant, nom, référence, description, catégorie, prix unitaire, quantité disponible, seuil minimal, fournisseur associé.

| Colonne | Type | Null | Défaut | Contrainte / index | Description |
|---|---|:-:|---|---|---|
| id | bigint | non | identity | PK | Identifiant |
| name | varchar(200) | non | — | IX GIN trigramme `product_name_trgm` sur `upper(name)` | Nom du produit |
| reference | varchar(50) | non | — | UQ `product_reference_ci_unique` sur `upper(reference)` ; IX GIN trigramme `product_reference_trgm` sur `upper(reference)` | Référence (ex. `PRD-00123`) |
| description | text | non | `''` | — | Description |
| category_id | bigint | non | — | FK→`catalog_category` (PROTECT) | Catégorie |
| supplier_id | bigint | non | — | FK→`catalog_supplier` (PROTECT) | Fournisseur associé |
| unit_price | numeric(12,2) | non | — | CK `product_unit_price_gte_0` : `unit_price >= 0` | Prix unitaire (MRU) |
| quantity | integer | non | `0` | CK `product_quantity_gte_0` : `quantity >= 0` | Quantité disponible — **modifiée uniquement par `record_movement`** |
| min_threshold | integer | non | `0` | CK `product_min_threshold_gte_0` | Seuil minimal de stock |
| lead_time_days | smallint | oui | `NULL` | CK `product_lead_time_range` : `NULL` ou `1..365` | Délai propre au produit (surcharge celui du fournisseur) |
| is_active | boolean | non | `true` | IX `product_active_category_ix (is_active, category_id)` | `false` = archivé |
| created_at | timestamptz | non | `now()` | — | Création |
| updated_at | timestamptz | non | `now()` | — | Dernière modification |

Les index GIN trigrammes (extension `pg_trgm`, activée par migration `TrigramExtension`) accélèrent la recherche `?search=` sur le nom et la référence. Ils portent sur `upper(…)` car Django traduit la recherche insensible à la casse (`icontains`) en `UPPER(col) LIKE UPPER('%…%')` : un index sur la colonne brute ne serait pas utilisé. La référence est enregistrée en majuscules.

### 2.5 `StockMovement` — table `inventory_stockmovement`

Mouvement **immuable** (cahier §5.5, §10 « enregistrées et vérifiables »).

| Colonne | Type | Null | Défaut | Contrainte / index | Description |
|---|---|:-:|---|---|---|
| id | bigint | non | identity | PK | Identifiant |
| product_id | bigint | non | — | FK→`catalog_product` (PROTECT) | Produit concerné |
| movement_type | varchar(10) | non | — | CK `movement_type_valid` : `IN`, `OUT`, `ADJUSTMENT` | Nature du mouvement |
| reason | varchar(20) | oui | `NULL` | CK `movement_reason_valid` : `NULL` ou `SALE`, `INTERNAL_USE`, `LOSS`, `RETURN_TO_SUPPLIER` | Motif de sortie (OUT uniquement) |
| quantity | integer | non | — | voir contraintes par type | Quantité (> 0 pour IN / OUT ; delta signé ≠ 0 pour ADJUSTMENT) |
| quantity_after | integer | non | — | CK `movement_quantity_after_gte_0` | Stock du produit juste après l'opération |
| occurred_at | timestamptz | non | — | — | Date de l'opération (date de réception pour une entrée) |
| supplier_id | bigint | oui | `NULL` | FK→`catalog_supplier` (PROTECT) | Fournisseur (obligatoire pour IN, interdit sinon) |
| purchase_order_line_id | bigint | oui | `NULL` | FK→`inventory_purchaseorderline` (PROTECT) | Ligne de commande réceptionnée (IN uniquement) ; la commande s'obtient par la ligne |
| created_by_id | bigint | non | — | FK→`accounts_user` (PROTECT) | Responsable de l'opération |
| comment | text | non | `''` | — | Commentaire (obligatoire pour ADJUSTMENT) |
| created_at | timestamptz | non | `now()` | — | Horodatage d'enregistrement |

Contraintes de cohérence par type :

| Nom | Expression |
|---|---|
| `movement_in_valid` | `movement_type <> 'IN' OR (quantity > 0 AND reason IS NULL AND supplier_id IS NOT NULL)` |
| `movement_out_valid` | `movement_type <> 'OUT' OR (quantity > 0 AND reason IS NOT NULL AND supplier_id IS NULL)` |
| `movement_adjustment_valid` | `movement_type <> 'ADJUSTMENT' OR (quantity <> 0 AND reason IS NULL AND supplier_id IS NULL AND comment <> '')` |
| `movement_po_only_in` | `purchase_order_line_id IS NULL OR movement_type = 'IN'` |

Index : `movement_product_occurred_ix (product_id, occurred_at)`, `movement_occurred_ix (occurred_at DESC, id DESC)`, `movement_type_occurred_ix (movement_type, occurred_at)`, `movement_user_occurred_ix (created_by_id, occurred_at)`.

Immuabilité : en plus du refus applicatif (405 sur `PUT/PATCH/DELETE`), un trigger PostgreSQL `stockmovement_immutable` (`BEFORE UPDATE OR DELETE … FOR EACH ROW`) lève une exception. La remise à zéro des données de démonstration utilise `TRUNCATE`, qui n'est pas concerné.

### 2.6 `PurchaseOrder` — table `inventory_purchaseorder`

Commande fournisseur **à plusieurs lignes** (ajout justifié par §6.2 « commandes en attente »). Une commande concerne un seul fournisseur ; chaque ligne porte un produit dont le fournisseur principal est celui de la commande. Le statut est **dérivé des lignes** par le service à chaque réception ou annulation.

| Colonne | Type | Null | Défaut | Contrainte / index | Description |
|---|---|:-:|---|---|---|
| id | bigint | non | identity | PK | Identifiant |
| number | varchar(20) | non | — | UQ | Numéro `CMD-AAAA-NNNN`, attribué par le service (séquence annuelle) |
| supplier_id | bigint | non | — | FK→`catalog_supplier` (PROTECT) | Fournisseur |
| status | varchar(20) | non | `'PENDING'` | CK `po_status_valid` | `PENDING`, `PARTIALLY_RECEIVED`, `RECEIVED`, `CANCELLED` |
| ordered_at | timestamptz | non | `now()` | — | Date de commande (début du délai de livraison) |
| expected_at | date | oui | `NULL` | — | Livraison prévue (par défaut `ordered_at` + délai effectif du fournisseur) |
| received_at | timestamptz | oui | `NULL` | — | Date de la réception qui **complète** la commande (fin du délai de livraison) |
| cancelled_at | timestamptz | oui | `NULL` | — | Date d'annulation |
| created_by_id | bigint | non | — | FK→`accounts_user` (PROTECT) | Auteur |
| notes | text | non | `''` | — | Remarques (motif d'annulation inclus) |
| created_at | timestamptz | non | `now()` | — | Création |
| updated_at | timestamptz | non | `now()` | — | Dernière modification |

| Contrainte | Expression |
|---|---|
| `po_received_consistent` | `(status = 'RECEIVED') = (received_at IS NOT NULL)` |
| `po_cancelled_consistent` | `(status = 'CANCELLED') = (cancelled_at IS NOT NULL)` |

Index : `po_status_expected_ix (status, expected_at)` (commandes en cours, retards), `po_supplier_ordered_ix (supplier_id, ordered_at)` (historique, délais mesurés).

Règles applicatives (non exprimables en `CHECK`, car elles portent sur plusieurs tables) : produit de chaque ligne rattaché au fournisseur de la commande ; statut = fonction des lignes (`RECEIVED` si toutes complètes, `PARTIALLY_RECEIVED` si au moins une unité reçue, sinon `PENDING`) ; lignes modifiables uniquement tant que la commande est `PENDING`. Elles sont garanties par `create_purchase_order` / `receive_purchase_order` et couvertes par les tests de service.

### 2.6.1 `PurchaseOrderLine` — table `inventory_purchaseorderline`

| Colonne | Type | Null | Défaut | Contrainte / index | Description |
|---|---|:-:|---|---|---|
| id | bigint | non | identity | PK | Identifiant |
| order_id | bigint | non | — | FK→`inventory_purchaseorder` (CASCADE) | Commande |
| product_id | bigint | non | — | FK→`catalog_product` (PROTECT) ; IX `po_line_product_ix (product_id)` | Produit commandé |
| quantity | integer | non | — | CK `po_line_quantity_gt_0` : `quantity > 0` | Quantité commandée |
| quantity_received | integer | non | `0` | CK `po_line_received_range` : `quantity_received BETWEEN 0 AND quantity` | Quantité déjà reçue (somme des mouvements `IN` liés) |
| unit_cost | numeric(12,2) | non | — | CK `po_line_unit_cost_gte_0` | Coût unitaire d'achat |
| recommendation_id | bigint | oui | `NULL` | FK→`analytics_recommendation` (SET NULL), UQ | Recommandation d'origine (une ligne au plus par recommandation) ; colonne ajoutée avec la table `analytics_recommendation` (Phase 7) |

UQ `po_line_order_product_unique (order_id, product_id)` : un produit apparaît une seule fois par commande. Le `CASCADE` vers la commande ne joue jamais en pratique : une commande ne se supprime pas (405), et une ligne référencée par un mouvement est protégée (`PROTECT`).

Quantité en attente d'un produit (position de stock du réapprovisionnement) : `Σ (quantity − quantity_received)` des lignes dont la commande est `PENDING` ou `PARTIALLY_RECEIVED`.

### 2.7 `Alert` — table `inventory_alert`

| Colonne | Type | Null | Défaut | Contrainte / index | Description |
|---|---|:-:|---|---|---|
| id | bigint | non | identity | PK | Identifiant |
| product_id | bigint | non | — | FK→`catalog_product` (PROTECT) | Produit |
| type | varchar(15) | non | — | CK `alert_type_valid` : `LOW_STOCK`, `OUT_OF_STOCK`, `CLASS_CHANGE` | Type d'alerte |
| message | varchar(255) | non | — | — | Message en français prêt à afficher |
| context | jsonb | non | `'{}'` | — | Données au déclenchement (`quantity`, `min_threshold`, ou `old_class` / `new_class`) |
| created_at | timestamptz | non | `now()` | IX `alert_open_ix (resolved_at, created_at)` | Ouverture |
| resolved_at | timestamptz | oui | `NULL` | — | Résolution (`NULL` = ouverte) |
| resolved_by_id | bigint | oui | `NULL` | FK→`accounts_user` (SET NULL) | `NULL` = résolution automatique |

Contrainte d'unicité partielle `alert_one_open_per_type` : `UNIQUE (product_id, type) WHERE resolved_at IS NULL` — une seule alerte ouverte par produit et par type ; l'historique reste en base.

### 2.8 `AnalyticsRun` — table `analytics_analyticsrun`

| Colonne | Type | Null | Défaut | Contrainte / index | Description |
|---|---|:-:|---|---|---|
| id | bigint | non | identity | PK | Identifiant |
| parent_id | bigint | oui | `NULL` | FK→`analytics_analyticsrun` (CASCADE) | Exécution `ALL` parente (étapes de la chaîne) |
| module | varchar(15) | non | — | CK `run_module_valid` | `ABC_XYZ`, `FORECAST`, `REPLENISHMENT`, `ANOMALIES`, `ALL` |
| status | varchar(10) | non | `'QUEUED'` | CK `run_status_valid` | `QUEUED`, `RUNNING`, `SUCCESS`, `FAILED` |
| triggered_by_id | bigint | oui | `NULL` | FK→`accounts_user` (SET NULL) | Déclencheur (`NULL` = Celery beat / commande CLI) |
| celery_task_id | varchar(255) | non | `''` | — | Identifiant de la tâche Celery |
| parameters | jsonb | non | `'{}'` | — | Paramètres effectifs (copie des `SystemSettings` + surcharges) |
| summary | jsonb | non | `'{}'` | — | Résultats agrégés (nombre de produits, métriques, durées) |
| error | text | non | `''` | — | Message d'erreur si `FAILED` |
| created_at | timestamptz | non | `now()` | — | Mise en file |
| started_at | timestamptz | oui | `NULL` | — | Début |
| finished_at | timestamptz | oui | `NULL` | — | Fin |

- UQ partielle `run_one_active_per_module` : `UNIQUE (module) WHERE status IN ('QUEUED','RUNNING')` — garantit au niveau base « une seule exécution active par module » (→ 409).
- CK `run_finished_consistent` : `status NOT IN ('SUCCESS','FAILED') OR finished_at IS NOT NULL`.
- IX `run_module_status_finished_ix (module, status, finished_at DESC)` — recherche de « la dernière exécution réussie ».

### 2.9 `Forecast` — table `analytics_forecast`

Une ligne par produit, par semaine prévue, par exécution.

| Colonne | Type | Null | Défaut | Contrainte / index | Description |
|---|---|:-:|---|---|---|
| id | bigint | non | identity | PK | Identifiant |
| run_id | bigint | non | — | FK→`analytics_analyticsrun` (CASCADE) | Exécution |
| product_id | bigint | non | — | FK→`catalog_product` (CASCADE) | Produit |
| model_name | varchar(50) | non | — | — | Modèle retenu (`croston_sba`, `hist_gradient_boosting`…) |
| model_params | jsonb | non | `'{}'` | — | Hyperparamètres retenus |
| period_start | date | non | — | IX `forecast_product_period_ix (product_id, period_start)` | Lundi de la semaine prévue |
| horizon | smallint | non | — | CK `forecast_horizon_range` : `1..12` | Rang de la semaine (1 = semaine suivante) |
| predicted_qty | numeric(12,2) | non | — | CK `forecast_interval_valid` : `0 <= lower <= predicted_qty <= upper` | Demande estimée |
| lower | numeric(12,2) | non | — | idem | Borne basse de l'intervalle à 80 % |
| upper | numeric(12,2) | non | — | idem | Borne haute de l'intervalle à 80 % |
| actual_qty | integer | oui | `NULL` | IX partiel `forecast_pending_actual_ix (period_start) WHERE actual_qty IS NULL` | Demande réelle, remplie quand la semaine est écoulée |
| metrics | jsonb | non | `'{}'` | — | MAE, RMSE, WAPE, biais du modèle retenu (backtest), ceux de la référence naïve, comparatif de tous les candidats, raison du choix, classes et profil de demande utilisés, semaines d'historique, demande totale de l'horizon et son intervalle |
| feature_importances | jsonb | oui | `NULL` | — | Importance des variables (modèles ML, importance par permutation, somme = 1) |
| trend | jsonb | non | `'{}'` | — | Tendance : `direction` (`UP` / `DOWN` / `STABLE`), `change_pct`, phrase en français |
| seasonality | jsonb | non | `'{}'` | — | Saisonnalité : indice mensuel, mois de pointe, phrase en français |
| is_low_confidence | boolean | non | `false` | — | Historique < 8 semaines → modèle global, « confiance faible » |
| explanation | text | non | `''` | — | Explication en français |
| created_at | timestamptz | non | `now()` | — | Création |

UQ `forecast_run_product_period_unique (run_id, product_id, period_start)`.

Les résultats propres au produit (`model_name`, `metrics`, `trend`, `seasonality`…) sont répétés sur chaque semaine de l'horizon : une ligne suffit pour décrire la prévision d'un produit (la vue d'ensemble lit `horizon = 1`).

### 2.10 `Recommendation` — table `analytics_recommendation`

Une recommandation par produit actif ayant une prévision, par exécution du module de réapprovisionnement.

| Colonne | Type | Null | Défaut | Contrainte / index | Description |
|---|---|:-:|---|---|---|
| id | bigint | non | identity | PK | Identifiant |
| run_id | bigint | non | — | FK→`analytics_analyticsrun` (CASCADE) | Exécution |
| product_id | bigint | non | — | FK→`catalog_product` (CASCADE) | Produit |
| avg_daily_demand | numeric(12,4) | non | — | CK ≥ 0 | d : demande moyenne journalière prévue |
| demand_std_daily | numeric(12,4) | non | — | CK ≥ 0 | σ : écart-type de la demande journalière |
| lead_time_mean_days | numeric(6,2) | non | — | CK > 0 | L : délai moyen mesuré (ou déclaré) |
| lead_time_std_days | numeric(6,2) | non | — | CK ≥ 0 | σ_L : écart-type du délai |
| service_level | numeric(4,3) | non | — | CK `0.5..0.999` | Taux de service cible (selon la classe ABC) |
| on_hand | integer | non | — | CK ≥ 0 | Stock physique au calcul |
| pending_qty | integer | non | — | CK ≥ 0 | Quantités restant à recevoir sur commandes `PENDING` |
| inventory_position | integer | non | — | — | Position de stock = `on_hand + pending_qty` |
| days_of_cover | numeric(8,1) | oui | `NULL` | — | Couverture = position / d (`NULL` si d = 0) |
| safety_stock | integer | non | — | CK ≥ 0 | SS |
| reorder_point | integer | non | — | CK ≥ 0 | ROP (point de commande) |
| eoq | integer | non | — | CK ≥ 0 | Quantité économique de commande |
| suggested_qty | integer | non | — | CK ≥ 0 | Quantité suggérée |
| suggested_date | date | non | — | — | Date indicative de commande |
| priority | varchar(6) | non | — | CK `HIGH`, `MEDIUM`, `LOW` | Priorité |
| estimated_cost | numeric(12,2) | non | — | CK ≥ 0 | `suggested_qty × unit_price` |
| within_budget | boolean | oui | `NULL` | — | Retenue dans le budget (`NULL` si pas de budget) |
| budget_note | text | non | `''` | — | Raison de l'exclusion budgétaire |
| simulation | jsonb | non | `'{}'` | — | Simulation de politique (recommandée vs seuil actuel) |
| rationale | text | non | — | — | Justification en français |
| status | varchar(10) | non | `'OPEN'` | CK `OPEN`, `ORDERED`, `DISMISSED` | État |
| decided_by_id | bigint | oui | `NULL` | FK→`accounts_user` (SET NULL) | Auteur de la décision |
| decided_at | timestamptz | oui | `NULL` | — | Date de la décision |
| dismiss_reason | text | non | `''` | — | Motif si ignorée |
| created_at | timestamptz | non | `now()` | — | Création |

- UQ `recommendation_run_product_unique (run_id, product_id)`.
- CK `recommendation_decision_consistent` : `status = 'OPEN' OR (decided_by_id IS NOT NULL AND decided_at IS NOT NULL)` — note : `decided_by_id` peut devenir `NULL` si l'utilisateur est supprimé définitivement (cas exclu : les utilisateurs avec historique sont désactivés).
- IX `recommendation_status_priority_ix (status, priority)`.

### 2.11 `Anomaly` — table `analytics_anomaly`

| Colonne | Type | Null | Défaut | Contrainte / index | Description |
|---|---|:-:|---|---|---|
| id | bigint | non | identity | PK | Identifiant |
| run_id | bigint | non | — | FK→`analytics_analyticsrun` (CASCADE) | Exécution de détection |
| product_id | bigint | non | — | FK→`catalog_product` (CASCADE) | Produit |
| movement_id | bigint | oui | `NULL` | FK→`inventory_stockmovement` (PROTECT) | Mouvement principal (`NULL` pour une anomalie agrégée) |
| user_id | bigint | oui | `NULL` | FK→`accounts_user` (SET NULL) | Utilisateur à l'origine des mouvements |
| kind | varchar(25) | non | — | CK `anomaly_kind_valid` | `LARGE_OUT`, `BURST`, `SUDDEN_VARIATION`, `STOCK_INCONSISTENCY`, `LARGE_ADJUSTMENT`, `FREQUENT_ADJUSTMENTS`, `LOSS_SPIKE`, `OFF_HOURS`, `ML_OUTLIER` |
| score | numeric(5,4) | non | — | CK `anomaly_score_range` : `0..1` | Score d'ensemble |
| risk_level | varchar(6) | non | — | CK `LOW`, `MEDIUM`, `HIGH` | Niveau de risque |
| explanation | text | non | — | — | Phrase en français décrivant ce qui s'est passé |
| contributing_factors | jsonb | non | `'[]'` | — | Règles déclenchées et principales variables ML |
| fingerprint | varchar(64) | non | — | UQ | Empreinte `sha256(kind, product, movement ou fenêtre)` — empêche de signaler deux fois la même anomalie |
| occurred_at | timestamptz | non | — | IX `anomaly_status_risk_occurred_ix (status, risk_level, occurred_at)` ; IX `anomaly_product_occurred_ix (product_id, occurred_at)` | Moment de l'événement suspect |
| status | varchar(15) | non | `'NEW'` | CK `NEW`, `CONFIRMED`, `JUSTIFIED`, `FALSE_POSITIVE` | État de vérification |
| review_comment | text | non | `''` | — | Commentaire de vérification |
| reviewed_by_id | bigint | oui | `NULL` | FK→`accounts_user` (SET NULL) | Vérificateur |
| reviewed_at | timestamptz | oui | `NULL` | — | Date de vérification |
| detected_at | timestamptz | non | `now()` | — | Date de détection |

| Contrainte | Expression |
|---|---|
| `anomaly_review_consistent` | `status = 'NEW' OR reviewed_at IS NOT NULL` |
| `anomaly_justification_comment` | `status NOT IN ('JUSTIFIED','FALSE_POSITIVE') OR review_comment <> ''` |

Table d'association `analytics_anomaly_related_movements (anomaly_id FK CASCADE, stockmovement_id FK PROTECT, UQ (anomaly_id, stockmovement_id))` : mouvements concernés par une anomalie agrégée (rafale, variation soudaine).

### 2.12 `ProductClassification` — table `analytics_productclassification`

| Colonne | Type | Null | Défaut | Contrainte / index | Description |
|---|---|:-:|---|---|---|
| id | bigint | non | identity | PK | Identifiant |
| run_id | bigint | non | — | FK→`analytics_analyticsrun` (CASCADE) | Exécution |
| product_id | bigint | non | — | FK→`catalog_product` (CASCADE) | Produit |
| abc_class | char(1) | non | — | CK `A`, `B`, `C` ; IX `classification_cell_ix (abc_class, xyz_class)` | Classe ABC |
| xyz_class | char(1) | non | — | CK `X`, `Y`, `Z` | Classe XYZ |
| demand_profile | varchar(15) | non | — | CK `SMOOTH`, `ERRATIC`, `INTERMITTENT`, `LUMPY`, `NO_DEMAND` | Profil Syntetos–Boylan |
| demand_qty | integer | non | — | CK ≥ 0 | Demande totale sur la période |
| consumption_value | numeric(14,2) | non | — | CK `classification_value_gte_0` | Σ demande × prix unitaire |
| value_share | numeric(7,6) | non | — | CK `classification_share_range` `0..1` | Part de la valeur totale |
| cumulative_share | numeric(7,6) | non | — | CK `classification_cumulative_range` `0..1` | Part cumulée (tri décroissant) |
| cv | numeric(8,4) | oui | `NULL` | — | Coefficient de variation de la demande mensuelle (`NULL` si aucune demande) |
| adi | numeric(8,4) | oui | `NULL` | — | Intervalle moyen entre demandes |
| cv2 | numeric(8,4) | oui | `NULL` | — | CV² des demandes non nulles |
| previous_abc_class | char(1) | oui | `NULL` | — | Classe ABC à l'exécution précédente |
| previous_xyz_class | char(1) | oui | `NULL` | — | Classe XYZ à l'exécution précédente |
| explanation | varchar(400) | non | — | — | Explication en français affichée telle quelle (« Classe A : 9,8 % de la valeur consommée… ») |
| period_start | date | non | — | CK `period_start < period_end` | Début de la période analysée |
| period_end | date | non | — | — | Fin de la période analysée |
| created_at | timestamptz | non | `now()` | — | Création |

UQ `classification_run_product_unique (run_id, product_id)` ; IX `classification_history_ix (product_id, created_at)` (historique des classes ; un nom d'index Django tient en 30 caractères).

### 2.13 `AuditLog` — table `core_auditlog`

Journal d'audit **append-only** (cahier §7 « Traçabilité »).

| Colonne | Type | Null | Défaut | Contrainte / index | Description |
|---|---|:-:|---|---|---|
| id | bigint | non | identity | PK | Identifiant |
| actor_id | bigint | oui | `NULL` | FK→`accounts_user` (PROTECT) ; IX `audit_actor_created_ix (actor_id, created_at)` | Auteur (`NULL` = système : Celery beat, commande CLI). `PROTECT` et non `SET NULL` : la mise à `NULL` serait un `UPDATE`, refusé par le trigger `auditlog_immutable` |
| action | varchar(30) | non | — | CK `audit_action_valid` ; IX `audit_action_created_ix (action, created_at)` | Voir énumération `AuditAction` |
| target_type | varchar(50) | non | `''` | IX `audit_target_ix (target_type, target_id)` | Type de l'objet (`catalog.product`…) |
| target_id | bigint | oui | `NULL` | idem | Identifiant de l'objet |
| target_repr | varchar(255) | non | `''` | — | Libellé lisible (« PRD-00123 — Riz parfumé 5 kg ») |
| changes | jsonb | non | `'{}'` | — | `{"champ": [avant, après]}` ou données de l'opération |
| ip | inet | oui | `NULL` | — | Adresse IP du client |
| created_at | timestamptz | non | `now()` | IX `audit_created_ix (created_at)` | Horodatage |

Trigger `auditlog_immutable` (`BEFORE UPDATE OR DELETE`) : interdit la modification et la suppression.

Valeurs de `action` : `CREATE`, `UPDATE`, `ARCHIVE`, `DELETE`, `LOGIN`, `LOGIN_FAILED`, `LOGOUT`, `PASSWORD_CHANGE`, `STOCK_MOVEMENT`, `PO_RECEIVE`, `PO_CANCEL`, `RECOMMENDATION_ORDER`, `RECOMMENDATION_DISMISS`, `ANOMALY_REVIEW`, `ALERT_RESOLVE`, `ANALYTICS_RUN`, `SETTINGS_CHANGE`.

### 2.14 `SystemSettings` — table `core_systemsettings`

Singleton (une seule ligne, `id = 1`, CK `settings_singleton` : `id = 1`).

| Colonne | Type | Null | Défaut | Contrainte | Description |
|---|---|:-:|---|---|---|
| id | smallint | non | `1` | PK, CK `id = 1` | Identifiant unique |
| company_name | varchar(150) | non | `'SmartStock'` | — | Nom affiché dans les rapports PDF |
| currency | varchar(3) | non | `'MRU'` | — | Code ISO 4217 |
| abc_threshold_a | numeric(4,3) | non | `0.800` | CK `0 < a < b < 1` | Part cumulée max. de la classe A |
| abc_threshold_b | numeric(4,3) | non | `0.950` | idem | Part cumulée max. de la classe B |
| xyz_threshold_x | numeric(4,2) | non | `0.50` | CK `0 < x < y` | CV max. de la classe X |
| xyz_threshold_y | numeric(4,2) | non | `1.00` | idem | CV max. de la classe Y |
| classification_months | smallint | non | `12` | CK `3..36` | Période d'analyse ABC/XYZ (mois) |
| service_level_a | numeric(4,3) | non | `0.980` | CK `0.5..0.999` | Taux de service classe A |
| service_level_b | numeric(4,3) | non | `0.950` | idem | Taux de service classe B |
| service_level_c | numeric(4,3) | non | `0.900` | idem | Taux de service classe C |
| ordering_cost | numeric(12,2) | non | `500.00` | CK ≥ 0 | Coût de passation d'une commande (S) |
| holding_cost_rate | numeric(4,3) | non | `0.200` | CK `0 < r <= 1` | Taux annuel de possession (H = prix × taux) |
| purchase_budget | numeric(12,2) | oui | `NULL` | CK `NULL` ou > 0 | Budget d'achat optionnel |
| forecast_horizon_weeks | smallint | non | `4` | CK `1..12` | Horizon de prévision |
| simulation_months | smallint | non | `6` | CK `1..18` | Période rejouée par la simulation |
| anomaly_zscore_threshold | numeric(4,2) | non | `3.50` | CK > 0 | Seuil du z-score robuste |
| anomaly_burst_count | smallint | non | `5` | CK ≥ 2 | Mouvements pour une rafale |
| anomaly_burst_window_minutes | smallint | non | `60` | CK ≥ 1 | Fenêtre d'une rafale |
| working_days | smallint[] | non | `{1,2,3,4,5}` | CK `settings_working_days_valid` : non vide, valeurs `1..7` (ISO 8601, 1 = lundi) | Jours ouvrés (lundi–vendredi par défaut) |
| working_hours_start | time | non | `08:00` | CK `start < end` | Début des heures ouvrées |
| working_hours_end | time | non | `18:00` | idem | Fin des heures ouvrées. Jours et heures ouvrés sont évalués dans le fuseau `Africa/Nouakchott` par le détecteur `OFF_HOURS` |
| anomaly_medium_threshold | numeric(4,3) | non | `0.400` | CK `0 < medium < high <= 1` | Score minimal « risque moyen » |
| anomaly_high_threshold | numeric(4,3) | non | `0.700` | idem | Score minimal « risque élevé » |
| ensemble_weight_rules | numeric(4,3) | non | `0.500` | CK `rules + iforest + lof = 1` | Poids des règles |
| ensemble_weight_iforest | numeric(4,3) | non | `0.300` | idem | Poids d'IsolationForest |
| ensemble_weight_lof | numeric(4,3) | non | `0.200` | idem | Poids de LocalOutlierFactor |
| iforest_contamination | numeric(4,3) | non | `0.020` | CK `0 < c <= 0.5` | Contamination d'IsolationForest |
| nightly_analytics_enabled | boolean | non | `true` | — | Analyse `ALL` chaque nuit à 02:00 |
| updated_by_id | bigint | oui | `NULL` | FK→`accounts_user` (SET NULL) | Dernier modificateur |
| updated_at | timestamptz | non | `now()` | — | Dernière modification |

---

## 3. Récapitulatif des contraintes et index PostgreSQL

### 3.1 Contraintes d'unicité

| Table | Nom | Définition |
|---|---|---|
| accounts_user | `user_email_ci_unique` | `UNIQUE (lower(email))` |
| catalog_category | `category_name_ci_unique` | `UNIQUE (lower(name))` |
| catalog_supplier | `supplier_name_ci_unique` | `UNIQUE (lower(name))` |
| catalog_product | `product_reference_ci_unique` | `UNIQUE (upper(reference))` |
| inventory_purchaseorder | `po_number_unique` | `UNIQUE (number)` |
| inventory_purchaseorderline | `po_line_recommendation_unique` | `UNIQUE (recommendation_id)` (les `NULL` sont autorisés en nombre) |
| inventory_purchaseorderline | `po_line_order_product_unique` | `UNIQUE (order_id, product_id)` |
| inventory_alert | `alert_one_open_per_type` | `UNIQUE (product_id, type) WHERE resolved_at IS NULL` |
| analytics_analyticsrun | `run_one_active_per_module` | `UNIQUE (module) WHERE status IN ('QUEUED','RUNNING')` |
| analytics_forecast | `forecast_run_product_period_unique` | `UNIQUE (run_id, product_id, period_start)` |
| analytics_recommendation | `recommendation_run_product_unique` | `UNIQUE (run_id, product_id)` |
| analytics_anomaly | `anomaly_fingerprint_unique` | `UNIQUE (fingerprint)` |
| analytics_productclassification | `classification_run_product_unique` | `UNIQUE (run_id, product_id)` |

### 3.2 Contraintes de vérification

| Table | Nom | Définition |
|---|---|---|
| accounts_user | `user_role_valid` | `role IN ('ADMIN','MANAGER')` |
| catalog_supplier | `supplier_lead_time_range` | `lead_time_days BETWEEN 1 AND 365` |
| catalog_product | `product_quantity_gte_0` | `quantity >= 0` |
| catalog_product | `product_unit_price_gte_0` | `unit_price >= 0` |
| catalog_product | `product_min_threshold_gte_0` | `min_threshold >= 0` |
| catalog_product | `product_lead_time_range` | `lead_time_days IS NULL OR lead_time_days BETWEEN 1 AND 365` |
| inventory_stockmovement | `movement_type_valid`, `movement_reason_valid` | valeurs des énumérations |
| inventory_stockmovement | `movement_in_valid`, `movement_out_valid`, `movement_adjustment_valid`, `movement_po_only_in` | voir § 2.5 |
| inventory_stockmovement | `movement_quantity_after_gte_0` | `quantity_after >= 0` |
| inventory_purchaseorder | `po_status_valid`, `po_received_consistent`, `po_cancelled_consistent` | voir § 2.6 |
| inventory_purchaseorderline | `po_line_quantity_gt_0`, `po_line_received_range`, `po_line_unit_cost_gte_0` | voir § 2.6.1 |
| inventory_alert | `alert_type_valid` | valeurs de l'énumération |
| analytics_analyticsrun | `run_module_valid`, `run_status_valid`, `run_finished_consistent` | voir § 2.8 |
| analytics_forecast | `forecast_horizon_range`, `forecast_interval_valid` | voir § 2.9 |
| analytics_recommendation | `recommendation_*_gte_0`, `recommendation_priority_valid`, `recommendation_status_valid`, `recommendation_decision_consistent` | voir § 2.10 |
| analytics_anomaly | `anomaly_kind_valid`, `anomaly_score_range`, `anomaly_risk_valid`, `anomaly_status_valid`, `anomaly_review_consistent`, `anomaly_justification_comment` | voir § 2.11 |
| analytics_productclassification | `classification_abc_valid`, `classification_xyz_valid`, `classification_profile_valid`, `classification_value_gte_0`, `classification_share_range`, `classification_cumulative_range`, `classification_period_valid` | voir § 2.12 |
| core_systemsettings | `settings_singleton`, `settings_working_days_valid` et contraintes d'intervalles | voir § 2.14 |
| core_auditlog | `audit_action_valid` | valeurs de l'énumération |

### 3.3 Index (hors clés primaires, uniques et index automatiques des clés étrangères)

| Table | Nom | Colonnes | Usage |
|---|---|---|---|
| accounts_user | `user_active_ix` | `(is_active)` | Liste des comptes actifs |
| catalog_category | `category_active_ix` | `(is_active)` | Listes |
| catalog_supplier | `supplier_active_ix` | `(is_active)` | Listes |
| catalog_product | `product_name_trgm` | GIN `(upper(name) gin_trgm_ops)` | Recherche par nom |
| catalog_product | `product_reference_trgm` | GIN `(upper(reference) gin_trgm_ops)` | Recherche par référence |
| catalog_product | `product_active_category_ix` | `(is_active, category_id)` | Filtre catégorie |
| inventory_stockmovement | `movement_product_occurred_ix` | `(product_id, occurred_at)` | Historique d'un produit, séries de demande |
| inventory_stockmovement | `movement_occurred_ix` | `(occurred_at DESC, id DESC)` | Ordre par défaut de l'historique des mouvements (les 25 plus récents sans trier la table) |
| inventory_stockmovement | `movement_type_occurred_ix` | `(movement_type, occurred_at)` | Graphiques, rapports par période |
| inventory_stockmovement | `movement_user_occurred_ix` | `(created_by_id, occurred_at)` | Filtre par responsable, détection de rafales |
| inventory_purchaseorder | `po_status_expected_ix` | `(status, expected_at)` | Commandes en attente |
| inventory_purchaseorder | `po_supplier_ordered_ix` | `(supplier_id, ordered_at)` | Historique d'approvisionnement, délais |
| inventory_purchaseorderline | `po_line_product_ix` | `(product_id)` | Quantités en attente (position de stock), commandes d'un produit |
| inventory_alert | `alert_open_ix` | `(resolved_at, created_at)` | Alertes ouvertes / historique |
| analytics_analyticsrun | `run_module_status_finished_ix` | `(module, status, finished_at DESC)` | Dernière exécution réussie |
| analytics_forecast | `forecast_product_period_ix` | `(product_id, period_start)` | Graphique prévision / réel |
| analytics_forecast | `forecast_pending_actual_ix` | `(period_start) WHERE actual_qty IS NULL` | Remplissage des valeurs réelles |
| analytics_recommendation | `recommendation_status_priority_ix` | `(status, priority)` | Liste triée par priorité |
| analytics_anomaly | `anomaly_status_risk_occurred_ix` | `(status, risk_level, occurred_at)` | Onglets par statut / risque |
| analytics_anomaly | `anomaly_product_occurred_ix` | `(product_id, occurred_at)` | Anomalies d'un produit |
| analytics_productclassification | `classification_cell_ix` | `(abc_class, xyz_class)` | Matrice ABC/XYZ |
| analytics_productclassification | `classification_history_ix` | `(product_id, created_at)` | Historique des classes |
| core_auditlog | `audit_created_ix`, `audit_actor_created_ix`, `audit_action_created_ix`, `audit_target_ix` | voir § 2.13 | Filtres du journal |

### 3.4 Triggers et extensions

| Objet | Rôle |
|---|---|
| Extension `pg_trgm` | Index trigrammes pour la recherche texte |
| Trigger `stockmovement_immutable` | Refuse `UPDATE` / `DELETE` sur `inventory_stockmovement` |
| Trigger `auditlog_immutable` | Refuse `UPDATE` / `DELETE` sur `core_auditlog` |

### 3.5 Règles `ON DELETE`

- `PROTECT` sur toutes les références depuis l'historique opérationnel (mouvements, commandes, lignes de commande, alertes) : un produit, un fournisseur, une catégorie ou un utilisateur référencé ne peut pas être supprimé physiquement — il est **archivé** (`is_active = false`).
- `CASCADE` des résultats analytiques vers leur `AnalyticsRun` et leur produit (résultats recalculables).
- `SET NULL` pour les auteurs facultatifs des résultats (`triggered_by`, `reviewed_by`, `decided_by`, `resolved_by`, `Anomaly.user`, `updated_by`) et pour `PurchaseOrderLine.recommendation`.
- `CASCADE` de `PurchaseOrderLine` vers `PurchaseOrder` (composition).
- `PROTECT` pour `AuditLog.actor` : le journal est immuable, un utilisateur qui y figure est donc toujours désactivé, jamais supprimé.
- En pratique, l'API ne supprime jamais physiquement un utilisateur (`DELETE users/{id}/` = désactivation) ; les règles `SET NULL` ne jouent que pour une suppression d'exploitation via l'admin Django d'un compte sans historique.
