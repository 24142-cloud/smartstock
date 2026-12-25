# Spécification de l'API REST — SmartStock

> Référence fonctionnelle de l'API Django REST Framework. Le contrat exécutable est le
> schéma OpenAPI 3 généré par drf-spectacular (`/api/schema/`, exporté dans
> `docs/api/openapi.yaml` à partir de la phase 3) ; ce document en fixe le contenu
> attendu. Les entités et champs sont ceux de `docs/database/erd.md` et
> `docs/uml/class-diagram.md`.

## Sommaire

1. [Conventions générales](#1-conventions-générales)
2. [Authentification](#2-authentification--auth)
3. [Utilisateurs](#3-utilisateurs--users)
4. [Catégories](#4-catégories--categories)
5. [Fournisseurs](#5-fournisseurs--suppliers)
6. [Produits](#6-produits--products)
7. [Mouvements de stock](#7-mouvements-de-stock--movements)
8. [Commandes fournisseurs](#8-commandes-fournisseurs--purchase-orders)
9. [Alertes](#9-alertes--alerts)
10. [Tableau de bord](#10-tableau-de-bord--dashboard)
11. [Analyses intelligentes](#11-analyses-intelligentes--analytics)
12. [Rapports](#12-rapports--reports)
13. [Système](#13-système)
14. [Routes BFF Next.js](#14-routes-bff-nextjs)
15. [Matrice des autorisations](#15-matrice-des-autorisations)
16. [Index des endpoints et sections du cahier](#16-index-des-endpoints-et-sections-du-cahier)

---

## 1. Conventions générales

### 1.1 Base, format, versions

- URL de base : `/api/v1/` (ex. `http://localhost:8000/api/v1/products/`). Les chemins ci-dessous sont relatifs à cette base, sauf mention contraire.
- JSON en `snake_case`, encodage UTF-8. Dates `YYYY-MM-DD`, horodatages ISO 8601 avec fuseau (`2026-12-22T14:05:00+00:00`). Montants et mesures décimales sérialisés en **chaînes** (`"12345.50"`) pour ne pas perdre de précision.
- Chaque champ d'énumération est accompagné de son libellé français `<champ>_display` (ex. `"status": "PENDING", "status_display": "En attente"`).
- Les objets liés sont imbriqués sous forme résumée en lecture (`"product": {"id": 12, "reference": "PRD-00012", "name": "Riz parfumé 5 kg"}`) et passés par identifiant en écriture (`"product": 12`).
- Seules les méthodes listées sont acceptées ; toute autre méthode renvoie **405**.

### 1.2 Authentification et rôles

- En-tête `Authorization: Bearer <access>` (ajouté par le BFF Next.js, jamais par le navigateur).
- Jeton d'accès valable 15 min, jeton de rafraîchissement 7 jours, rotation + liste noire (SimpleJWT).
- Rôles : **Admin** (`ADMIN`) et **Gestionnaire** (`MANAGER`). Colonne « Rôles » : `Public` = sans authentification, `Tous` = Admin et Gestionnaire actifs, `Admin` = administrateur uniquement.
- Classes de permission DRF : `IsAuthenticatedStaff` (Tous), `IsAdmin`, `IsAdminOrReadOnly` (lecture Tous, écriture Admin).

### 1.3 Pagination

Toutes les listes marquées « paginée » utilisent `?page=` (défaut 1) et `?page_size=` (défaut 25, max 100) :

```json
{
  "count": 60,
  "next": "http://localhost:8000/api/v1/products/?page=3&page_size=25",
  "previous": "http://localhost:8000/api/v1/products/?page=1&page_size=25",
  "results": [ { "...": "..." } ]
}
```

`?page` au-delà de la dernière page → 404 (`not_found`).

### 1.4 Filtres, recherche, tri

- Filtres django-filter : `?<champ>=<valeur>` ; listes de valeurs séparées par des virgules (`?status=PENDING,RECEIVED`).
- Intervalles de dates : `?date_from=2026-01-01&date_to=2026-03-31` (bornes incluses, sur le champ de date principal de la ressource).
- Recherche texte : `?search=riz`.
- Tri : `?ordering=-occurred_at` (préfixe `-` = décroissant) ; champs autorisés indiqués par ressource.

### 1.5 Format d'erreur standard

Toute erreur (4xx, 5xx) a le même format, produit par le gestionnaire d'exceptions personnalisé ; les messages sont en français.

```json
{
  "type": "validation_error",
  "detail": "Certains champs sont invalides.",
  "errors": {
    "reason": ["Le motif est obligatoire pour une sortie."],
    "quantity": ["Assurez-vous que cette valeur est supérieure ou égale à 1."]
  }
}
```

| HTTP | `type` | Quand |
|---|---|---|
| 400 | `validation_error` | Données invalides ; `errors` détaille par champ (`non_field_errors` pour les règles inter-champs) |
| 400 | `parse_error` | JSON mal formé |
| 401 | `not_authenticated` | Jeton absent |
| 401 | `authentication_failed` | Identifiants ou jeton invalides, expirés, révoqués ; compte désactivé |
| 403 | `permission_denied` | Rôle insuffisant (« Vous n'avez pas les droits nécessaires pour cette action. ») |
| 404 | `not_found` | Ressource inexistante |
| 405 | `method_not_allowed` | Méthode non autorisée (ex. modification d'un mouvement) |
| 409 | `conflict` | Règle métier violée : stock insuffisant, exécution déjà en cours, commande déjà réceptionnée, objet archivé… |
| 415 | `unsupported_media_type` | Corps non JSON |
| 429 | `throttled` | Trop de tentatives (`detail` indique le délai d'attente) |
| 500 | `server_error` | Erreur inattendue (message générique, détail dans les journaux serveur) |
| 503 | `service_unavailable` | Base ou Redis indisponible (`health/`) |

`errors` vaut `{}` quand l'erreur ne concerne pas un champ. Pour un conflit lié à un champ, ce champ est renseigné :

```json
{
  "type": "conflict",
  "detail": "Stock insuffisant : 42 unités disponibles, 50 demandées.",
  "errors": { "quantity": ["Stock insuffisant : 42 unités disponibles."] }
}
```

### 1.6 Codes communs

Sauf mention contraire, chaque endpoint authentifié peut renvoyer **401** (non authentifié), **403** (rôle insuffisant, pour les endpoints Admin), **404** (pour les routes `{id}`), **405** (méthode non listée) et **429** (limitation globale : 120 requêtes / minute / utilisateur). Les tableaux ci-dessous listent les codes de succès et les codes spécifiques.

### 1.7 Journalisation

Toute écriture réussie (création, modification, archivage, mouvement, réception, annulation, décision, vérification, changement de paramètres, connexion) crée une entrée `AuditLog` dans la même transaction (cahier §7 « Traçabilité »).

---

## 2. Authentification — `auth/`

Cahier §5.1.

| Méthode | Chemin | Rôles | Corps | Réponse | Codes |
|---|---|---|---|---|---|
| POST | `auth/login/` | Public | `{email, password}` | `{access, refresh, user: UserMe}` | 200 ; 400 champ manquant ; 401 « Email ou mot de passe incorrect. » ; 429 après 5 tentatives / minute / IP, ou 10 / minute / compte |
| POST | `auth/refresh/` | Public | `{refresh}` | `{access, refresh}` (rotation : l'ancien refresh est mis en liste noire) | 200 ; 400 ; 401 jeton invalide, expiré ou révoqué |
| POST | `auth/logout/` | Tous | `{refresh}` | — | 204 ; 400 ; 401 |
| GET | `auth/me/` | Tous | — | `UserMe` | 200 ; 401 |
| PATCH | `auth/me/` | Tous | `{first_name?, last_name?, phone?}` | `UserMe` | 200 ; 400 ; 401 — `email`, `role` et `is_active` sont en lecture seule (400 s'ils sont envoyés) |
| POST | `auth/change-password/` | Tous | `{current_password, new_password}` | — | 204 ; 400 (`current_password` incorrect, validateurs Django sur `new_password`) ; 401 ; 429 (5 tentatives / minute par compte) |

`UserMe` :

```json
{
  "id": 1, "email": "admin@smartstock.mr", "first_name": "Mariem", "last_name": "Sidi",
  "full_name": "Mariem Sidi", "phone": "+22236000001",
  "role": "ADMIN", "role_display": "Administrateur",
  "last_login": "2026-12-22T08:01:12+00:00"
}
```

Les connexions réussies et échouées sont journalisées (`LOGIN`, `LOGIN_FAILED`), sans le mot de passe. L'adresse IP (limite de connexion, journal) est lue dans `X-Forwarded-For` quand `API_NUM_PROXIES` ≥ 1 (le BFF Next.js transmet celle du navigateur) ; comme un client peut forger cet en-tête si l'application est exposée sans proxy inverse, une seconde limite de 10 tentatives / minute s'applique par compte. En production, Django n'est joignable que par le BFF (port 8000 non publié) et le BFF se trouve derrière un proxy inverse qui ajoute l'adresse du client à `X-Forwarded-For` ; le BFF transmet la dernière adresse de cet en-tête. Un jeton de rafraîchissement ne sert qu'une fois, même pour deux requêtes simultanées (verrou sur l'utilisateur). Le jeton de rafraîchissement porte une revendication `role`, utilisée seulement par `proxy.ts` pour l'orientation (l'API revérifie le rôle en base à chaque requête). Après `change-password`, tous les jetons de rafraîchissement existants de l'utilisateur sont révoqués et le BFF reconnecte la session courante.

---

## 3. Utilisateurs — `users/`

Cahier §4 (Administrateur : « Gérer les comptes utilisateurs »), §5.1.

| Méthode | Chemin | Rôles | Paramètres / corps | Réponse | Codes |
|---|---|---|---|---|---|
| GET | `users/` | Admin | filtres `role`, `is_active` ; `search` (email, prénom, nom) ; `ordering` (`last_name`, `email`, `date_joined`, `last_login`) | paginée `User` | 200 ; 403 |
| POST | `users/` | Admin | `{email, first_name, last_name, phone?, role, password}` | `User` | 201 ; 400 (email déjà utilisé, mot de passe trop faible) ; 403 |
| GET | `users/{id}/` | Admin | — | `User` | 200 ; 403 ; 404 |
| PATCH | `users/{id}/` | Admin | `{first_name?, last_name?, phone?, role?, is_active?}` | `User` | 200 ; 400 ; 403 ; 404 ; 409 (retirer le rôle Admin ou désactiver le dernier administrateur actif, se désactiver soi-même) |
| DELETE | `users/{id}/` | Admin | — | — (le compte est **désactivé** : `is_active = false`, jetons révoqués) | 204 ; 403 ; 404 ; 409 (soi-même, dernier administrateur actif) |
| POST | `users/{id}/set-password/` | Admin | `{new_password}` | — | 204 ; 400 ; 403 ; 404 |

`User` = `UserMe` + `is_active`, `date_joined`. `PUT` n'est pas proposé (405). Les comptes techniques de l'administration Django (`is_superuser` ou `is_staff`) ne sont modifiables, désactivables ou réinitialisables que par un super-utilisateur : 403 sinon, pour qu'un administrateur de l'application ne puisse pas prendre la main sur `/admin/`.

---

## 4. Catégories — `categories/`

Cahier §5.3, §5.2 (« Classer les produits par catégorie »).

| Méthode | Chemin | Rôles | Paramètres / corps | Réponse | Codes |
|---|---|---|---|---|---|
| GET | `categories/` | Tous | `is_active` (défaut `true`) ; `search` (nom) ; `ordering` (`name`, `product_count`) | paginée `Category` | 200 |
| POST | `categories/` | Admin | `{name, description?}` | `Category` | 201 ; 400 (nom déjà utilisé) ; 403 |
| GET | `categories/{id}/` | Tous | — | `Category` | 200 ; 404 |
| PATCH | `categories/{id}/` | Admin | `{name?, description?, is_active?}` | `Category` | 200 ; 400 ; 403 ; 404 |
| DELETE | `categories/{id}/` | Admin | — | voir ci-dessous | 204 supprimée ; 200 archivée ; 403 ; 404 ; 409 contient des produits actifs (« Impossible de supprimer cette catégorie : 3 produits actifs y sont rattachés. Archivez-les ou changez-les de catégorie. ») |
| GET | `categories/{id}/products/` | Tous | mêmes filtres que `products/` | paginée `ProductListItem` | 200 ; 404 |

`Category` : `{id, name, description, is_active, product_count, created_at, updated_at}` (`product_count` = produits actifs, annoté en SQL). Noms uniques sans tenir compte de la casse (400 « Une catégorie porte déjà ce nom. »).

Suppression (règle commune catégories, fournisseurs, produits) : si rien ne référence l'objet → suppression physique, **204** ; si un historique existe → archivage (`is_active = false`), **200** avec `{"result": "archived", "object": {…}}` ; restauration par `PATCH {"is_active": true}`. `PATCH {"is_active": false}` archive avec les mêmes refus (409) que `DELETE`. La présence d'un historique est décidée par la base : toutes les clés étrangères vers le catalogue sont `PROTECT`. Les listes ignorent les objets archivés sauf `is_active=false` ; le détail `{id}/` répond toujours.

---

## 5. Fournisseurs — `suppliers/`

Cahier §5.4.

| Méthode | Chemin | Rôles | Paramètres / corps | Réponse | Codes |
|---|---|---|---|---|---|
| GET | `suppliers/` | Tous | `is_active` (défaut `true`) ; `search` (nom, contact, téléphone, email) ; `ordering` (`name`, `lead_time_days`, `product_count`) | paginée `Supplier` | 200 |
| POST | `suppliers/` | Admin | `{name, contact_person?, phone?, email?, address?, lead_time_days}` | `Supplier` | 201 ; 400 ; 403 |
| GET | `suppliers/{id}/` | Tous | — | `Supplier` | 200 ; 404 |
| PATCH | `suppliers/{id}/` | Admin | champs de création + `is_active` | `Supplier` | 200 ; 400 ; 403 ; 404 |
| DELETE | `suppliers/{id}/` | Admin | — | règle de suppression § 4 | 204 ; 200 archivé ; 403 ; 404 ; 409 produits actifs ou commandes en cours (`PENDING`, `PARTIALLY_RECEIVED`) |
| GET | `suppliers/{id}/supply-history/` | Tous | `date_from`, `date_to` (sur `occurred_at`), `product` ; `ordering` (`occurred_at`) | paginée `SupplyEntry` | 200 ; 400 dates incohérentes ; 404 |
| GET | `suppliers/{id}/lead-time-stats/` | Tous | `months` (défaut 12) | `LeadTimeStats` | 200 ; 404 |

`Supplier` : `{id, name, contact_person, phone, email, address, lead_time_days, is_active, product_count, pending_orders_count, created_at, updated_at}` — `pending_orders_count` = commandes en cours (`PENDING`, `PARTIALLY_RECEIVED`). `phone` au format `+222` suivi de 8 chiffres ; `lead_time_days` de 1 à 365.

`SupplyEntry` (une entrée de stock venant de ce fournisseur) :

```json
{
  "movement_id": 5821, "occurred_at": "2026-11-18T09:40:00+00:00",
  "product": {"id": 12, "reference": "PRD-00012", "name": "Riz parfumé 5 kg"},
  "quantity": 200,
  "purchase_order": {"id": 311, "number": "CMD-2026-0311", "status": "PARTIALLY_RECEIVED", "line_id": 902},
  "unit_cost": "410.00", "total_cost": "82000.00",
  "created_by": {"id": 2, "full_name": "Ahmed Vall"}
}
```

`LeadTimeStats` :

```json
{
  "declared_days": 7,
  "measured": {"mean_days": 8.4, "std_days": 1.9, "min_days": 5, "max_days": 13, "sample_size": 23},
  "effective_days": 8.4, "source": "HISTORY",
  "on_time_rate": "0.739",
  "orders_received": 23, "orders_pending": 2,
  "received_value": "1843500.00",
  "monthly": [{"month": "2026-01", "mean_days": 7.5, "orders": 2}]
}
```

Délai mesuré = `ordered_at → received_at` des commandes `RECEIVED` (réception complète) dont la réception tombe dans la période : les `months` derniers mois civils, mois en cours compris (`period_start` = premier jour de la période, `monthly` = un élément par mois, `mean_days` vide sans commande). `std_days` est l'écart type d'échantillon (0 pour une seule commande) ; sans aucune commande reçue, les valeurs de `measured` sont vides et `on_time_rate` aussi. `source` vaut `DECLARED` quand moins de 3 commandes complètes existent (repli sur `lead_time_days`) ; ce délai effectif fixe la livraison prévue par défaut d'une nouvelle commande. `on_time_rate` = part des commandes reçues au plus tard à `expected_at` ; `received_value` = valeur (coût de ligne) des entrées issues de commandes sur la période ; `orders_pending` = commandes en cours, toutes dates.

---

## 6. Produits — `products/`

Cahier §5.2, §4 (« Consulter les quantités disponibles »), §6.4 (« Identifier les produits nécessitant une surveillance particulière »).

| Méthode | Chemin | Rôles | Paramètres / corps | Réponse | Codes |
|---|---|---|---|---|---|
| GET | `products/` | Tous | `category`, `supplier`, `stock_status` (`ok`, `low`, `out`), `abc_class`, `xyz_class`, `is_active` (défaut `true`) ; `search` (nom, référence) ; `ordering` (`name`, `reference`, `quantity`, `unit_price`, `stock_value`, `days_of_cover`, `updated_at`) | paginée `ProductListItem` | 200 ; 400 filtre invalide |
| POST | `products/` | Admin | `{name, reference, description?, category, supplier, unit_price, min_threshold, lead_time_days?, initial_quantity?}` | `ProductDetail` | 201 ; 400 (référence déjà utilisée, catégorie ou fournisseur archivé) ; 403 |
| GET | `products/{id}/` | Tous | — | `ProductDetail` | 200 ; 404 |
| PATCH | `products/{id}/` | Admin | champs de création sauf `initial_quantity`, + `is_active` | `ProductDetail` | 200 ; 400 (`quantity` envoyé : « La quantité se modifie uniquement par un mouvement de stock. ») ; 403 ; 404 |
| DELETE | `products/{id}/` | Admin | — | règle de suppression § 4 | 204 ; 200 archivé ; 403 ; 404 ; 409 stock non nul ou ligne dans une commande en cours (`PENDING`, `PARTIALLY_RECEIVED`) |
| GET | `products/{id}/movements/` | Tous | `movement_type`, `reason`, `date_from`, `date_to` ; `ordering` | paginée `Movement` | 200 ; 404 |
| GET | `products/{id}/insights/` | Tous | — | `ProductInsights` | 200 ; 404 |
| GET | `products/{id}/stock-history/` | Tous | `days` (défaut 180, max 730) | `StockHistory` | 200 ; 400 ; 404 |

Les objets liés en lecture portent aussi `is_active` (`"category": {"id": 1, "name": "Alimentation", "is_active": true}`). La référence est enregistrée en majuscules et unique sans tenir compte de la casse. Une catégorie ou un fournisseur archivé est refusé (400 sur le champ) à la création, et à la restauration d'un produit. `effective_lead_time_days` = délai du produit, sinon délai déclaré du fournisseur.

Champs livrés par phase : `abc_class` et `xyz_class` (classes de la dernière classification réussie, `null` avant la première ; filtres `abc_class` et `xyz_class`, plusieurs valeurs séparées par des virgules) avec la classification ABC/XYZ (Phase 7, partie A), `days_of_cover` (et son tri) avec les prévisions ; `initial_quantity`, `open_alerts`, `movements/` et `stock-history/` avec les mouvements (Phase 5, partie B) ; le refus 409 « ligne dans une commande en cours » et `quantity_on_order` avec les commandes (Phase 5, partie C) ; `insights/` avec les analyses (Phase 7). D'ici là ces champs sont absents de la réponse, jamais simulés.

`initial_quantity` (facultatif, > 0) crée dans la même transaction un mouvement `ADJUSTMENT` commenté « Stock initial à la création du produit » — `quantity` n'est jamais écrit directement.

`ProductListItem` :

```json
{
  "id": 12, "reference": "PRD-00012", "name": "Riz parfumé 5 kg",
  "category": {"id": 1, "name": "Alimentation"},
  "supplier": {"id": 3, "name": "Société Mauritanienne de Distribution"},
  "unit_price": "450.00", "quantity": 42, "min_threshold": 50,
  "stock_status": "low", "stock_status_display": "Stock faible",
  "stock_value": "18900.00",
  "abc_class": "A", "xyz_class": "X", "days_of_cover": "6.2",
  "is_active": true
}
```

`ProductDetail` = `ProductListItem` + `description`, `lead_time_days`, `effective_lead_time_days`, `open_alerts` (liste `Alert` résumée), `quantity_on_order` (unités restant à recevoir sur les commandes en cours), `created_at`, `updated_at`.

`ProductInsights` (une seule requête pour la fiche produit) :

```json
{
  "product_id": 12,
  "stock": {"quantity": 42, "min_threshold": 50, "stock_status": "low", "stock_value": "18900.00", "days_of_cover": "6.2"},
  "classification": {"abc_class": "A", "xyz_class": "X", "cell": "AX", "demand_profile": "SMOOTH",
                     "advice": "Commandes régulières, contrôle serré du stock.", "previous_abc_class": "A"},
  "forecast": {"run_id": 88, "model_name": "holt", "is_low_confidence": false,
               "wape": "0.142", "explanation": "Modèle de Holt : demande régulière avec une légère tendance.",
               "next_weeks": [{"period_start": "2026-12-28", "predicted_qty": "61.00", "lower": "48.00", "upper": "75.00"}]},
  "recommendation": { "...": "Recommendation (§ 11.3) ou null" },
  "open_anomalies": {"count": 1, "items": [{"id": 401, "kind": "LARGE_OUT", "risk_level": "HIGH", "occurred_at": "2026-12-20T22:14:00+00:00"}]},
  "analytics_updated_at": "2026-12-22T02:04:31+00:00"
}
```

Chaque bloc analytique vaut `null` tant qu'aucune exécution réussie n'existe.

`StockHistory` : `{"product_id": 12, "min_threshold": 50, "reorder_point": 64, "points": [{"date": "2026-06-25", "quantity": 130}]}` — stock de fin de journée (fuseau de l'entreprise), reconstitué à rebours depuis la quantité actuelle et le delta signé des mouvements de chaque jour : un mouvement antidaté compte le jour où il a eu lieu (son `quantity_after` est le stock au moment de la saisie). Les jours antérieurs à la création du produit sont omis ; `reorder_point` est le point de commande du produit dans le dernier réapprovisionnement réussi (quel que soit l'état de la recommandation), `null` avant le premier ou pour un produit sans demande prévue.

Un produit créé sans `initial_quantity` est en rupture : l'alerte `OUT_OF_STOCK` s'ouvre aussitôt. Modifier `min_threshold`, archiver ou restaurer un produit réévalue ses alertes de stock (un produit archivé n'en garde aucune ouverte).

---

## 7. Mouvements de stock — `movements/`

Cahier §5.5, §5.8 (historique et filtre par période), §4 (« Consulter l'ensemble des mouvements de stock », « Enregistrer les entrées et sorties »).

| Méthode | Chemin | Rôles | Paramètres / corps | Réponse | Codes |
|---|---|---|---|---|---|
| GET | `movements/` | Tous | `movement_type`, `reason`, `product`, `category`, `supplier`, `created_by`, `purchase_order` (commande, via la ligne), `date_from`, `date_to` (sur `occurred_at`) ; `search` (nom / référence produit, commentaire) ; `ordering` (`occurred_at` — défaut `-occurred_at`, `quantity`) | paginée `Movement` | 200 ; 400 |
| POST | `movements/` | Tous | `MovementCreate` | `Movement` | 201 ; 400 ; 409 stock insuffisant, produit archivé |
| GET | `movements/{id}/` | Tous | — | `Movement` | 200 ; 404 |
| GET | `movements/authors/` | Tous | — | `[{id, full_name}]` (non paginée) : utilisateurs ayant saisi au moins un mouvement, options du filtre « Saisi par » | 200 |
| PUT, PATCH, DELETE | `movements/{id}/` | — | — | erreur `method_not_allowed` | **405** |

`MovementCreate` :

| Champ | Type | Règle |
|---|---|---|
| `product` | int | obligatoire, produit actif |
| `movement_type` | `IN` \| `OUT` \| `ADJUSTMENT` | obligatoire |
| `quantity` | int | `IN` / `OUT` : ≥ 1 ; `ADJUSTMENT` : delta signé ≠ 0 |
| `occurred_at` | datetime | défaut : maintenant ; ni dans le futur (tolérance 5 min), ni plus de 7 jours dans le passé |
| `reason` | `SALE` \| `INTERNAL_USE` \| `LOSS` \| `RETURN_TO_SUPPLIER` | obligatoire pour `OUT`, interdit sinon |
| `supplier` | int | obligatoire pour `IN` (défaut : fournisseur du produit), interdit sinon |
| `comment` | str | obligatoire pour `ADJUSTMENT` |

Les entrées issues d'une commande fournisseur passent par `purchase-orders/{id}/receive/`, qui crée un mouvement `IN` par ligne reçue et renseigne `purchase_order_line`.

`Movement` :

```json
{
  "id": 9001,
  "product": {"id": 12, "reference": "PRD-00012", "name": "Riz parfumé 5 kg"},
  "movement_type": "OUT", "movement_type_display": "Sortie",
  "reason": "SALE", "reason_display": "Vente",
  "quantity": 8, "quantity_after": 34,
  "occurred_at": "2026-12-22T10:12:00+00:00",
  "supplier": null, "purchase_order_line": null,
  "created_by": {"id": 2, "full_name": "Ahmed Vall"},
  "comment": "", "created_at": "2026-12-22T10:12:03+00:00"
}
```

Conflits (**409**) : sortie ou ajustement négatif supérieur au stock disponible (`InsufficientStockError`, message avec les quantités, aussi rattaché au champ `quantity` dans `errors`) ; produit archivé (`ArchivedObjectError`).

`date_from` postérieure à `date_to` → 400 sur `date_to` (« La date de fin doit être après la date de début. »), ici comme sur `alerts/`. `purchase_order_line` vaut `{"id": 902, "order_id": 311, "order_number": "CMD-2026-0311"}` pour une entrée issue d'une réception, `null` sinon.

---

## 8. Commandes fournisseurs — `purchase-orders/`

Cahier §6.2 (« commandes en attente »), §5.5 (entrées associées à un fournisseur), §5.4 (historique des approvisionnements).

Une commande concerne **un fournisseur** et porte **une ou plusieurs lignes** (un produit par ligne, chaque produit ayant ce fournisseur comme fournisseur principal). Son statut est **dérivé des lignes** : `PENDING` (rien reçu), `PARTIALLY_RECEIVED` (au moins une unité reçue, pas tout), `RECEIVED` (toutes les lignes complètes), `CANCELLED`. « En cours » = `PENDING` ou `PARTIALLY_RECEIVED`.

| Méthode | Chemin | Rôles | Paramètres / corps | Réponse | Codes |
|---|---|---|---|---|---|
| GET | `purchase-orders/` | Tous | `status`, `supplier`, `product` (commandes contenant ce produit), `overdue` (`true` = en cours et `expected_at` dépassée), `date_from`, `date_to` (sur `ordered_at`) ; `search` (numéro, nom / référence d'un produit) ; `ordering` (`ordered_at`, `expected_at`, `total_cost`) | paginée `PurchaseOrder` | 200 |
| POST | `purchase-orders/` | Tous | `PurchaseOrderCreate` | `PurchaseOrderDetail` | 201 ; 400 (aucune ligne, produit d'un autre fournisseur, produit en double, quantité ≤ 0) ; 409 produit ou fournisseur archivé |
| GET | `purchase-orders/{id}/` | Tous | — | `PurchaseOrderDetail` | 200 ; 404 |
| PATCH | `purchase-orders/{id}/` | Tous | `{expected_at?, notes?, lines?}` — `lines` remplace l'ensemble des lignes (mêmes règles qu'à la création) | `PurchaseOrderDetail` | 200 ; 400 ; 404 ; 409 lignes modifiées alors que la commande n'est plus `PENDING`, ou commande reçue / annulée |
| POST | `purchase-orders/{id}/receive/` | Tous | `{received_at?, comment?, lines: [{line, quantity}]}` | `PurchaseOrderDetail` | 200 ; 400 (aucune quantité > 0, quantité supérieure au reste à recevoir de la ligne, ligne d'une autre commande, date future) ; 404 ; 409 commande `RECEIVED` ou `CANCELLED` |
| POST | `purchase-orders/{id}/cancel/` | Tous | `{reason}` | `PurchaseOrderDetail` | 200 ; 400 motif manquant ; 404 ; 409 commande `RECEIVED` ou déjà `CANCELLED` |
| DELETE, PUT | `purchase-orders/{id}/` | — | — | — | **405** (une commande s'annule, elle ne se supprime pas) |

`PurchaseOrderCreate` :

```json
{
  "supplier": 3,
  "expected_at": "2026-12-30",
  "notes": "",
  "lines": [
    {"product": 12, "quantity": 200, "unit_cost": "410.00"},
    {"product": 15, "quantity": 60}
  ]
}
```

Valeurs par défaut : `unit_cost` = `unit_price` du produit ; `expected_at` = aujourd'hui + délai effectif du fournisseur. Le numéro `CMD-AAAA-NNNN` est attribué par le service. Erreur de ligne : `errors` indexé par position, ex. `{"lines": {"1": {"product": ["Ce produit n'est pas fourni par Société Mauritanienne de Distribution."]}}}`.

Le numéro suit une séquence annuelle (`CMD-2026-0001`, puis `CMD-2027-0001` au 1er janvier). `expected_at` ne peut pas être passée à la création, ni antérieure à la date de commande en modification, ni à plus d'un an (comme le plus long délai fournisseur) ; `notes` et `expected_at` se modifient tant que la commande est en cours, `lines` tant qu'elle est `PENDING`. `recommendation_id` est la recommandation de réapprovisionnement d'origine (`create-orders`), `null` pour une commande saisie à la main.

Réception (`receive`) : une quantité par ligne, partielle autorisée ; `received_at` (par défaut maintenant) suit la règle des mouvements (au plus 7 jours dans le passé, jamais dans le futur) et ne peut pas précéder `ordered_at` (à la minute près : le formulaire n'a pas de secondes) ; l'interface ne l'envoie pas quand la date et l'heure proposées sont gardées ; `comment` (par défaut « Réception de la commande CMD-… ») est repris sur chaque entrée ; les lignes absentes ou à 0 ne sont pas reçues. Chaque ligne reçue crée un mouvement `IN` lié (`purchase_order_line`) par `record_movement` et incrémente `quantity_received` ; le statut est recalculé ; `received_at` est fixé quand la dernière ligne est complète. Tout se fait dans une transaction. L'annulation d'une commande `PARTIALLY_RECEIVED` annule les restes ; les quantités reçues restent en stock. Le motif est ajouté aux remarques (« Annulation : … »).

`PurchaseOrder` (liste) :

```json
{
  "id": 311, "number": "CMD-2026-0311",
  "supplier": {"id": 3, "name": "Société Mauritanienne de Distribution"},
  "status": "PARTIALLY_RECEIVED", "status_display": "Partiellement reçue", "is_overdue": true,
  "lines_count": 2, "total_qty": 260, "received_qty": 120, "total_cost": "106400.00",
  "ordered_at": "2026-12-10T09:00:00+00:00", "expected_at": "2026-12-18",
  "received_at": null, "cancelled_at": null,
  "created_by": {"id": 2, "full_name": "Ahmed Vall"}, "notes": ""
}
```

`PurchaseOrderDetail` = `PurchaseOrder` + `lines` + `receptions` (liste `Movement` des entrées liées) :

```json
"lines": [
  {"id": 902, "product": {"id": 12, "reference": "PRD-00012", "name": "Riz parfumé 5 kg"},
   "quantity": 200, "quantity_received": 120, "remaining_qty": 80,
   "unit_cost": "410.00", "line_total": "82000.00", "recommendation_id": 1204},
  {"id": 903, "product": {"id": 15, "reference": "PRD-00015", "name": "Huile végétale 5 L"},
   "quantity": 60, "quantity_received": 0, "remaining_qty": 60,
   "unit_cost": "405.00", "line_total": "24300.00", "recommendation_id": null}
]
```

---

## 9. Alertes — `alerts/`

Cahier §5.6, §4 (« Recevoir les alertes de stock faible »).

| Méthode | Chemin | Rôles | Paramètres / corps | Réponse | Codes |
|---|---|---|---|---|---|
| GET | `alerts/` | Tous | `status` (`open`, `resolved`), `type`, `product`, `category`, `date_from`, `date_to` (sur `created_at`) ; `ordering` (`created_at`, défaut `-created_at`) | paginée `Alert` | 200 |
| GET | `alerts/{id}/` | Tous | — | `Alert` | 200 ; 404 |
| POST | `alerts/{id}/resolve/` | Tous | — | `Alert` | 200 ; 404 ; 409 alerte de stock (résolue automatiquement par une entrée) ou déjà résolue |

Les alertes `LOW_STOCK` et `OUT_OF_STOCK` sont ouvertes et résolues automatiquement par `record_movement` ; seules les alertes `CLASS_CHANGE` (produit de classe A qui change de classe) se clôturent à la main. Une résolution automatique laisse `resolved_by` à `null`. `open_recommendation_id` est la recommandation à traiter du dernier réapprovisionnement pour le produit (`null` sinon) : « Créer la commande » sur une alerte passe par `create-orders` avec elle.

`Alert` :

```json
{
  "id": 77,
  "product": {"id": 12, "reference": "PRD-00012", "name": "Riz parfumé 5 kg", "quantity": 42, "min_threshold": 50, "stock_status": "low"},
  "type": "LOW_STOCK", "type_display": "Stock faible",
  "message": "Stock faible : 42 unités pour un seuil de 50.",
  "context": {"quantity": 42, "min_threshold": 50},
  "created_at": "2026-12-21T16:30:00+00:00", "resolved_at": null, "resolved_by": null,
  "open_recommendation_id": 1204
}
```

---

## 10. Tableau de bord — `dashboard/`

Cahier §5.7, §6.2 (« Afficher des recommandations dans le tableau de bord »), §5.6 (« Afficher les alertes dans le tableau de bord »).

| Méthode | Chemin | Rôles | Paramètres | Réponse | Codes |
|---|---|---|---|---|---|
| GET | `dashboard/summary/` | Tous | — | `DashboardSummary` | 200 |
| GET | `dashboard/movements-chart/` | Tous | `period` (`7d`, `30d`, `90d`, `12m` ; défaut `30d`) | `MovementsChart` | 200 ; 400 période inconnue |
| GET | `dashboard/top-products/` | Tous | `order` (`most`, `least`), `days` (défaut 30, max 365), `limit` (défaut 5, max 20) | liste `TopProduct` | 200 ; 400 |

`DashboardSummary` — les indicateurs avec les chiffres de leur ligne secondaire, la liste
« À traiter » et les 10 dernières opérations :

```json
{
  "generated_at": "2026-12-22T14:05:00+00:00",
  "kpis": {
    "active_products": 63, "products_added_this_month": 3,
    "categories": 8, "categories_with_open_alerts": 6,
    "suppliers": 10, "open_orders": 8, "late_orders": 2,
    "stock_value": "4835120.00", "stock_value_30_days_ago": "4612400.00",
    "out_of_stock": 2, "out_of_stock_on_order": 1,
    "low_stock": 7, "low_stock_on_order": 5
  },
  "to_process": {
    "open_alerts": {"count": 9, "items": ["5 Alert ouvertes : ruptures d'abord, puis les plus récentes"]},
    "due_orders": {"count": 3, "items": ["5 PurchaseOrder en cours attendues aujourd'hui ou en retard, la plus ancienne date prévue d'abord"]},
    "watch_products": {"count": 4, "run_id": 89, "items": ["5 Classification : changements de classe d'abord, puis cellules AY, AZ, BZ par valeur consommée"]}
  },
  "recent_movements": ["10 derniers Movement"]
}
```

- `stock_value_30_days_ago` : valeur du stock des produits actifs il y a 30 jours, aux prix
  unitaires actuels (valeur actuelle − valeur des mouvements depuis) — pour la variation.
- `*_on_order` : produits concernés qui ont une ligne de commande en cours non soldée.
- `watch_products` (« Produits à surveiller ») : produits actifs de la dernière classification
  réussie dans les cellules `AY`, `AZ`, `BZ`, ou dont la classe a changé depuis l'exécution
  précédente ; `run_id` vaut `null` avant la première classification.
- `to_process.stockout_risks` (« Risque de rupture ») : produits actifs en stock dont la demande
  prévue épuise le stock avant la prochaine livraison — la première ligne de commande en cours non
  soldée (aujourd'hui au plus tôt si elle est en retard), sinon aujourd'hui + le délai du produit ;
  seule la période couverte par la prévision (12 semaines au plus) est simulée.
  `{count, run_id, items: [{product, quantity, stockout_date, days_left, next_delivery_date,
  delivery_source (ORDER | LEAD_TIME), order_id, order_number, expected_demand, explanation}]}`,
  la rupture la plus proche d'abord.
- `forecast_summary` (« Prévisions — 4 prochaines semaines », `null` avant la première prévision) :
  `{run_id, finished_at, weeks, period_start, period_end, expected_qty, expected_value (aux prix
  actuels), last_weeks_qty, last_weeks_value (les 4 dernières semaines complètes), change_pct,
  accuracy, naive_accuracy, stockout_risk_count, explanation}`.
- `to_process.recommendations` (« Commandes à passer ») : `{count, run_id, items}`, les recommandations
  `OPEN` du dernier réapprovisionnement à passer aujourd'hui ou en retard (`suggested_date` ≤
  aujourd'hui), triées par priorité puis date (5 au plus : `id`, `product`, `priority`,
  `suggested_qty`, `suggested_date`, `estimated_cost`, `days_of_cover`, `lead_time_mean_days`,
  `rationale`).
- `to_process.high_risk_anomalies` (« Anomalies à risque élevé ») : `{count, run_id, items}`, les
  anomalies `HIGH` encore `NEW`, les plus récentes d'abord (5 au plus, format `Anomaly`) ; `run_id`
  vaut `null` avant la première détection.

`MovementsChart` :

```json
{
  "period": "30d", "granularity": "day",
  "points": [{"date": "2026-11-23", "in_qty": 320, "out_qty": 280, "in_value": "131000.00", "out_value": "118400.00"}],
  "totals": {"in_qty": 9120, "out_qty": 8840, "in_value": "3920000.00", "out_value": "3802000.00"},
  "previous_totals": {"in_qty": 8410, "out_qty": 9015, "in_value": "3610000.00", "out_value": "3875000.00"}
}
```

`granularity` : `day` pour 7 j / 30 j (7 ou 30 points), `week` pour 90 j (13 semaines, `date` =
lundi), `month` pour 12 mois (`date` = 1er du mois) ; la période en cours est comprise et les
périodes sans mouvement valent 0. Entrées = mouvements `IN`, sorties = tous les `OUT` (pertes et
retours compris) ; les ajustements, qui sont des corrections, n'y figurent pas. Valeurs au prix
unitaire actuel. `previous_totals` : la période de même durée juste avant, `null` quand
l'historique ne la couvre pas entièrement (la comparaison serait trompeuse).

`TopProduct` : `{"product": {"id": 12, "reference": "ALI-001", "name": "Sucre en poudre, sac de 50 kg", "quantity": 70, "min_threshold": 78, "stock_status": "low"}, "demand_qty": 412, "demand_value": "185400.00", "trend": [88, 102, 97, 125]}`
— demande = sorties `SALE` + `INTERNAL_USE` des produits actifs sur les `days` derniers jours
(aujourd'hui compris) ; `trend` = demande par jour jusqu'à 31 jours, par semaine jusqu'à 120 jours,
par mois au-delà, la plus ancienne d'abord. `order=most` ne garde que les produits demandés ;
`order=least` garde ceux sans aucune demande (le stock dormant) ; égalités par nom.

---

## 11. Analyses intelligentes — `analytics/`

Cahier §6, §4 (« Accéder aux prévisions et aux recommandations », « Consulter les anomalies détectées », « Vérifier les mouvements inhabituels », « Consulter les analyses des produits »).

Par défaut, les listes de résultats renvoient ceux de la **dernière exécution réussie** du module concerné (paramètre `run` pour en choisir une autre).

### 11.1 Exécutions — `analytics/runs/`

| Méthode | Chemin | Rôles | Paramètres / corps | Réponse | Codes |
|---|---|---|---|---|---|
| GET | `analytics/runs/` | Tous | `module`, `status` (plusieurs séparés par des virgules), `triggered_by`, `scheduled` (`true` = sans auteur : planification ou ligne de commande), `date_from`, `date_to` ; `ordering` (`created_at`, défaut `-created_at`) — seules les exécutions sans parent sont listées | paginée `AnalyticsRun` | 200 |
| POST | `analytics/runs/` | Admin | `{module, parameters?}` — `module` parmi les modules disponibles (`ABC_XYZ`, `FORECAST`, `REPLENISHMENT`, `ANOMALIES`, `ALL`) ; `parameters` peut surcharger `classification_months` (3–36), `horizon_weeks` (1–12) et `simulation_months` (1–18) | `AnalyticsRun` (statut `QUEUED`) | **202** ; 400 module ou paramètre invalide ; 403 ; **409** une exécution du même module (ou une chaîne `ALL`) est déjà `QUEUED` / `RUNNING` |
| GET | `analytics/runs/{id}/` | Tous | — | `AnalyticsRun` | 200 ; 404 |

`AnalyticsRun` :

```json
{
  "id": 88, "module": "ALL", "module_display": "Toutes les analyses",
  "status": "RUNNING", "status_display": "En cours",
  "triggered_by": {"id": 1, "full_name": "Mariem Sidi"},
  "created_at": "2026-12-22T14:10:00+00:00", "started_at": "2026-12-22T14:10:01+00:00",
  "finished_at": null, "duration_seconds": null,
  "parameters": {"horizon_weeks": 4, "classification_months": 12},
  "summary": {},
  "error": "",
  "steps": [
    {"id": 89, "module": "ABC_XYZ", "status": "SUCCESS", "duration_seconds": 3.1, "summary": {"products": 60}},
    {"id": 90, "module": "FORECAST", "status": "RUNNING", "duration_seconds": null, "summary": {}},
    {"id": 91, "module": "REPLENISHMENT", "status": "QUEUED", "duration_seconds": null, "summary": {}},
    {"id": 92, "module": "ANOMALIES", "status": "QUEUED", "duration_seconds": null, "summary": {}}
  ]
}
```

Chaque élément de `steps` porte aussi `module_display`, `status_display`, `started_at`, `finished_at` et `error`. `parameters` contient les valeurs effectivement utilisées (copie de `SystemSettings` + surcharges). Une exécution restée `QUEUED` / `RUNNING` plus de 30 min (worker arrêté) est marquée `FAILED` « Interrompue » au déclenchement suivant.

Le frontend interroge `analytics/runs/{id}/` toutes les 2 s tant que le statut est `QUEUED` ou `RUNNING`.

### 11.2 Prévisions — `analytics/forecasts/`

Cahier §6.1.

| Méthode | Chemin | Rôles | Paramètres | Réponse | Codes |
|---|---|---|---|---|---|
| GET | `analytics/forecasts/` | Tous | `run`, `product`, `model_name`, `is_low_confidence`, `date_from`, `date_to` (sur `period_start`) ; `ordering` (`period_start`, `product`) | paginée `Forecast` | 200 |
| GET | `analytics/forecasts/overview/` | Tous | `run`, `category`, `abc_class`, `xyz_class`, `demand_profile`, `model_name`, `is_low_confidence`, `trend` (`UP`, `DOWN`, `STABLE`) ; `search` ; `ordering` (`wape`, `expected_qty`, `name`) | paginée `ForecastOverviewItem` | 200 |
| GET | `analytics/forecasts/summary/` | Tous | `run` | `ForecastSummary` | 200 ; 400 exécution inconnue |
| GET | `analytics/forecasts/by-product/{product_id}/` | Tous | `history_weeks` (défaut 52, max 104) | `ProductForecast` | 200 ; 404 produit inconnu ou sans prévision |

`Forecast` : `{id, run_id, product: {…}, model_name, model_params, period_start, horizon, predicted_qty, lower, upper, actual_qty, metrics, is_low_confidence, explanation}`.

`ForecastOverviewItem` : `{product, model_name, model_label, wape, accuracy (1 − WAPE), mae, bias, beats_naive, is_low_confidence, expected_qty (somme sur l'horizon), expected_lower, expected_upper (intervalle de la somme : écarts hebdomadaires additionnés en quadrature), last_period_actual_qty, realized_wape, realized_accuracy, realized_weeks (prévisions passées / réel sur les 12 dernières semaines), trend_direction, trend_label, abc_class, xyz_class, demand_profile, demand_profile_display, history_weeks, explanation}` — une ligne par produit (sa semaine `horizon = 1`).

`ForecastSummary` (cartes de /previsions) : `{run_id, finished_at, duration_seconds, products, horizon_weeks, period_start, period_end, evaluated (produits testés sur l'historique), beats_naive, beats_naive_share, wape, naive_wape (WAPE groupés : Σ|erreur| ÷ Σ réel sur tous les produits testés), accuracy, naive_accuracy, low_confidence, wins: [{model_name, label, count}], realized: {wape, accuracy, weeks}, peak_memory_mb, explanations}` — `realized` est recalculé à chaque appel ; `run_id` vaut `null` avant la première prévision.

`ProductForecast` (données du graphique de la fiche prévision) :

```json
{
  "product": {"id": 12, "reference": "PRD-00012", "name": "Riz parfumé 5 kg"},
  "run_id": 90,
  "history": [{"period_start": "2025-12-29", "actual_qty": 54}],
  "forecast": [{"period_start": "2026-12-28", "horizon": 1, "predicted_qty": "61.00", "lower": "48.00", "upper": "75.00"}],
  "past_forecasts": [{"period_start": "2026-12-14", "run_id": 74, "predicted_qty": "58.00", "lower": "45.00", "upper": "71.00", "actual_qty": 63}],
  "model": {"name": "holt", "label": "Lissage de Holt", "params": {"alpha": 0.3, "beta": 0.1},
            "reason": "Demande régulière avec tendance : Holt bat la référence naïve de 31 %.",
            "is_low_confidence": false, "feature_importances": null},
  "metrics": {"mae": "6.10", "rmse": "7.84", "wape": "0.142", "bias": "-0.8"},
  "candidates": [{"model_name": "naive", "mae": "9.20", "rmse": "11.30", "wape": "0.206", "bias": "0.1", "selected": false}],
  "realized_accuracy": {"wape": "0.158", "weeks": 12},
  "trend": {"direction": "UP", "change_pct": "0.12", "label": "Demande en hausse de 12 % sur les 12 dernières semaines par rapport aux 12 précédentes."},
  "seasonality": {"by_month": [{"month": 1, "avg_weekly_qty": "52.40", "index": "0.93"}], "peak_months": [7, 8], "label": "Demande plus forte en juillet et août."},
  "disclaimer": "Estimation statistique : la demande réelle peut se situer en dehors de l'intervalle affiché."
}
```

`ProductForecast` porte aussi `run_finished_at`, `naive_metrics`, `total` (demande et intervalle sur l'horizon), `demand_profile`, `demand_profile_display` et `history_weeks` ; `model.feature_importances` est une liste `[{feature, label, share}]` (vide hors modèles ML) ; `metrics` et `realized_accuracy` portent aussi `accuracy`. La semaine en cours n'est jamais prévue : `horizon = 1` est la semaine suivante.

Quand une semaine prévue est écoulée, `actual_qty` est rempli automatiquement (début de chaque exécution de prévision et tâche quotidienne de 01:30) ; `past_forecasts` garde, pour chaque semaine, la prévision de l'exécution la plus récente.

`trend` (`UP`, `DOWN`, `STABLE` ; ±5 % de seuil) et `seasonality` (indice mensuel = moyenne hebdomadaire du mois / moyenne globale, calculé sur tout l'historique) répondent au cahier §6.1 « Identifier les tendances de consommation » et « Étudier l'évolution de la demande selon les périodes ».

### 11.3 Recommandations — `analytics/recommendations/`

Cahier §6.2.

| Méthode | Chemin | Rôles | Paramètres / corps | Réponse | Codes |
|---|---|---|---|---|---|
| GET | `analytics/recommendations/` | Tous | `run`, `status` (défaut `OPEN`), `priority`, `product`, `supplier`, `category`, `abc_class`, `due_before` (date : `suggested_date` ≤), `within_budget` ; `ordering` (`priority`, `suggested_date`, `estimated_cost`, `days_of_cover`) | paginée `Recommendation` | 200 |
| GET | `analytics/recommendations/summary/` | Tous | `run` | `RecommendationSummary` | 200 |
| GET | `analytics/recommendations/{id}/` | Tous | — | `Recommendation` | 200 ; 404 |
| POST | `analytics/recommendations/create-orders/` | Tous | `{items: [{recommendation, quantity?, unit_cost?}], expected_at?, notes?}` (défauts : `suggested_qty`, prix du produit, aujourd'hui + délai du fournisseur) | `{orders: [PurchaseOrderDetail]}` | **201** ; 400 (liste vide, recommandation en double, quantité ≤ 0) ; 409 une recommandation n'est pas `OPEN`, vient d'une exécution dépassée, ou produit / fournisseur archivé (rien n'est créé) |
| POST | `analytics/recommendations/{id}/dismiss/` | Tous | `{reason}` | `Recommendation` | 200 ; 400 motif manquant ; 404 ; 409 non `OPEN` |

`Recommendation` :

```json
{
  "id": 1204, "run_id": 91,
  "product": {"id": 12, "reference": "PRD-00012", "name": "Riz parfumé 5 kg", "category": "Alimentation",
              "abc_class": "A", "unit_price": "450.00", "quantity": 28, "min_threshold": 40, "is_active": true,
              "supplier": {"id": 3, "name": "Société Mauritanienne de Distribution"}},
  "avg_daily_demand": "8.7500", "demand_std_daily": "2.1000",
  "lead_time_mean_days": "8.40", "lead_time_std_days": "1.90", "service_level": "0.980",
  "on_hand": 28, "pending_qty": 80, "inventory_position": 108, "days_of_cover": "12.3",
  "safety_stock": 37, "reorder_point": 111, "eoq": 180,
  "suggested_qty": 180, "suggested_date": "2026-12-22",
  "priority": "MEDIUM", "priority_display": "Moyenne",
  "estimated_cost": "81000.00", "within_budget": true, "budget_note": "",
  "rationale": "Commander 180 unités dès aujourd'hui : la position de stock (108 unités, commandes en cours comprises) est passée sous le point de commande (111) et ne couvre que 12,3 jours pour un délai de livraison moyen de 8,4 jours.",
  "simulation": {
    "months": 6, "start": "2026-06-22", "end": "2026-12-21", "lead_days": 8, "start_stock": 95,
    "lead_time_source": "HISTORY", "z": "2.05",
    "sentence": "Sur 6 mois, la politique recommandée aurait eu 0 jour de rupture contre 11 avec le seuil actuel (…).",
    "recommended": {"trigger": 111, "order_qty": 180, "stockout_days": 0, "fill_rate": "0.996", "demand": 1590, "served": 1584,
                    "orders": 9, "avg_stock_value": "41200.00", "holding_cost": "4120.00", "ordering_cost": "4500.00", "total_cost": "8620.00"},
    "current": {"trigger": 40, "order_qty": 150, "stockout_days": 11, "fill_rate": "0.931", "demand": 1590, "served": 1480,
                "orders": 10, "avg_stock_value": "29800.00", "holding_cost": "2980.00", "ordering_cost": "5000.00", "total_cost": "7980.00"},
    "daily": [{"date": "2026-06-22", "recommended": 130, "current": 75}]
  },
  "status": "OPEN", "status_display": "À traiter",
  "decided_by": null, "decided_at": null, "dismiss_reason": "",
  "purchase_order_line": null, "created_at": "2026-12-22T02:03:00+00:00"
}
```

Simulation (évaluation *walk-forward* : chaque politique n'utilise que des données antérieures au jour simulé) : la demande réelle des `simulation_months` derniers mois rejouée jour par jour, avec deux politiques qui partent du stock réel du premier jour, reçoivent leurs commandes après le délai moyen et perdent la demande non servie. **Recommandée** : point de commande et quantité économique recalculés chaque lundi à partir de la demande connue ce jour-là (moyenne des 28 derniers jours, écart-type des 84), comme l'analyse nocturne ; le délai L et σ_L viennent des livraisons reçues dans les 365 jours avant ce lundi (au moins 3, sinon le délai déclaré et σ_L = 0) ; z vient de la classe ABC calculée sur les 12 mois avant le début de la simulation (`policy_abc_class`, `policy_z`) ; `trigger` / `order_qty` sont ceux du dernier jour. **Actuelle** : seuil minimal fixe du produit, quantité habituellement commandée (médiane de ses lignes de commande passées avant le début de la simulation, sinon la quantité économique). Les livraisons simulées arrivent après le délai moyen réellement observé pendant la période. Jour de rupture = stock nul en fin de journée ou demande non servie.

`create-orders` regroupe les recommandations sélectionnées par fournisseur principal du produit : **une commande `PENDING` par fournisseur, une ligne par recommandation** ; chaque recommandation passe à `ORDERED` (`decided_by`, `decided_at`) ; tout ou rien dans une transaction. Le bouton « Créer la commande » d'une seule recommandation (fiche produit, alertes) appelle le même endpoint avec un seul élément. `purchase_order_line` vaut ensuite `{"id": 902, "order_id": 311, "order_number": "CMD-2026-0311"}`.

`RecommendationSummary` : `{run_id, generated_at, to_order_count (OPEN avec suggested_date ≤ aujourd'hui), open_count, high_priority_count, priorities: {HIGH, MEDIUM, LOW} (OPEN), total_estimated_cost (des commandes à passer aujourd'hui), budget: {amount, used, remaining, excluded_count} | null, simulation: {products, months, fewer_stockouts, recommended, current} | null (totaux : jours de rupture, taux de service global, valeur moyenne du stock, coûts, commandes), explanations}`.

Une recommandation par produit actif de la dernière prévision dont la demande attendue n'est pas nulle (rien à commander sinon). Budget : les commandes à passer aujourd'hui sont retenues par priorité, puis risque de rupture (couverture ÷ délai), puis classe ABC, tant que leur coût tient dans ce qui reste ; les autres ont `within_budget: false` et la raison dans `budget_note` ; les commandes à passer plus tard ont `within_budget: null`.

### 11.4 Anomalies — `analytics/anomalies/`

Cahier §6.3.

| Méthode | Chemin | Rôles | Paramètres / corps | Réponse | Codes |
|---|---|---|---|---|---|
| GET | `analytics/anomalies/` | Tous | `status`, `risk_level`, `kind`, `product`, `user` (plusieurs séparés par des virgules), `run`, `date_from`, `date_to` (sur `occurred_at`) ; `search` (nom ou référence du produit) ; `ordering` (`occurred_at` — défaut `-occurred_at`, `score`) — toutes exécutions confondues | paginée `Anomaly` | 200 ; 400 période invalide |
| GET | `analytics/anomalies/{id}/` | Tous | — | `AnomalyDetail` | 200 ; 404 |
| POST | `analytics/anomalies/{id}/review/` | Tous | `{status, comment}` — `status` ∈ `CONFIRMED`, `JUSTIFIED`, `FALSE_POSITIVE` ; `comment` (1 000 caractères au plus) obligatoire pour `JUSTIFIED` et `FALSE_POSITIVE` | `AnomalyDetail` | 200 ; 400 statut `NEW` ou commentaire manquant ; **403** un gestionnaire justifie ou écarte une anomalie sur ses propres mouvements, ou change la vérification d'un administrateur ; 404 |

Une anomalie déjà vérifiée peut être revue ; chaque vérification est journalisée (`ANOMALY_REVIEW`, avant / après). Une anomalie `JUSTIFIED` ou `FALSE_POSITIVE` sort ses mouvements de l'entraînement ML suivant, et le même motif (`kind`) n'est plus signalé pour ces mouvements ; une anomalie de groupe (rafale, journée, ajustements) qui gagne de nouveaux mouvements est complétée et repasse `NEW` (`summary.updated`). `OFF_HOURS` juge l'heure du mouvement et aussi son heure de saisie (`created_at`, 15 min de tolérance après la fermeture) : une date saisie à la main ne masque pas une saisie de nuit.

Détection (module `ANOMALIES`, dernier maillon de `ALL`) : les mouvements sont traités par mois de saisie (`created_at`), chaque mois avec des modèles ajustés sur les 365 jours saisis avant lui ; la première exécution commence 30 jours après le premier mouvement, les suivantes reprennent à `summary.scored_until`. Score d'ensemble = `ensemble_weight_rules` × force de la règle (0,6 au seuil, 1 au double) + `ensemble_weight_iforest` × score IsolationForest + `ensemble_weight_lof` × score LOF (scores ML ramenés à 0–1 : médiane d'entraînement → 0, quantile 1 − contamination → 0,5, maximum → 1) ; sans assez d'historique (300 mouvements), la règle seule. Risque `HIGH` dès `anomaly_high_threshold`, `MEDIUM` dès `anomaly_medium_threshold`. Une anomalie `ML_OUTLIER` n'est créée que pour un mouvement qu'aucune règle ne signale et dont le score atteint le seuil moyen. `fingerprint` = sha256(type | produit | fenêtre) unique : une nouvelle exécution ne crée jamais de doublon (`summary.skipped_duplicates`).

`Anomaly` :

```json
{
  "id": 401, "run_id": 92,
  "product": {"id": 12, "reference": "PRD-00012", "name": "Riz parfumé 5 kg"},
  "movement": {"id": 8990, "movement_type": "OUT", "reason": "SALE", "quantity": 140, "occurred_at": "2026-12-20T22:14:00+00:00"},
  "user": {"id": 4, "full_name": "Fatimetou Ely"},
  "kind": "LARGE_OUT", "kind_display": "Sortie anormalement élevée",
  "score": "0.8700", "risk_level": "HIGH", "risk_level_display": "Élevé",
  "explanation": "Sortie de 140 unités à 22:14, soit 17 fois la sortie habituelle de ce produit (8 unités).",
  "contributing_factors": [
    {"source": "rule", "name": "LARGE_OUT", "label": "Z-score robuste", "value": 12.4, "threshold": 3.5},
    {"source": "rule", "name": "OFF_HOURS", "label": "Hors heures ouvrées", "value": "22:14"},
    {"source": "isolation_forest", "name": "qty_ratio", "label": "Quantité / médiane du produit", "value": 17.5}
  ],
  "occurred_at": "2026-12-20T22:14:00+00:00", "detected_at": "2026-12-21T02:06:12+00:00",
  "status": "NEW", "status_display": "Nouvelle",
  "review_comment": "", "reviewed_by": null, "reviewed_at": null
}
```

`AnomalyDetail` = `Anomaly` + `related_movements` (liste `Movement`). Le graphique « mouvements récents du produit » utilise `products/{id}/movements/?date_from=…`.

### 11.5 Classification ABC/XYZ — `analytics/classifications/`

Cahier §6.4.

| Méthode | Chemin | Rôles | Paramètres | Réponse | Codes |
|---|---|---|---|---|---|
| GET | `analytics/classifications/` | Tous | `run`, `abc_class`, `xyz_class`, `cell` (ex. `AZ`), `demand_profile`, `needs_attention` (`true` = cellules `AY`, `AZ`, `BZ`), `changed` (`true` = classe différente de l'exécution précédente), `category`, `product`, `all_runs` (`true` avec `product` = historique des classes) ; `search` ; `ordering` (`consumption_value`, `cv`, `name`) | paginée `Classification` | 200 ; 400 (`all_runs` sans `product`) |
| GET | `analytics/classifications/matrix/` | Tous | `run` | `ClassificationMatrix` | 200 ; 400 `run` inconnu |
| GET | `analytics/classifications/pareto/` | Tous | `run` | `ParetoData` | 200 ; 400 `run` inconnu |

`Classification` : `{id, run_id, run_finished_at, product: {id, reference, name, category, unit_price}, abc_class, xyz_class, cell, demand_profile, demand_profile_display, demand_qty, consumption_value, value_share, cumulative_share, cv, adi, cv2, previous_abc_class, previous_xyz_class, previous_cell, class_changed, needs_attention, explanation, advice, period_start, period_end}` — `explanation` est la phrase en français du produit (« Classe A : 9,8 % de la valeur consommée ; avec les produits qui le précèdent, 41,2 % du total (seuil 80 %). Classe X : demande mensuelle régulière (CV 0,21 ≤ 0,50). »). Sans exécution réussie, la liste est vide.

`ClassificationMatrix` :

```json
{
  "run_id": 89, "finished_at": "2026-12-22T02:00:04+00:00",
  "period_start": "2025-12-01", "period_end": "2026-11-30",
  "total_value": "38214500.00", "product_count": 63,
  "explanations": ["Classe A : 14 produits (22,2 %) représentent 79,6 % de la valeur consommée.", "…"],
  "cells": [
    {"abc_class": "A", "xyz_class": "X", "product_count": 6, "consumption_value": "15744374.00", "value_share": "0.412",
     "needs_attention": false, "advice": "Commandes régulières et fréquentes, contrôle serré, stock de sécurité réduit."},
    {"abc_class": "A", "xyz_class": "Z", "product_count": 2, "value_share": "0.071",
     "needs_attention": true, "advice": "Stock de sécurité plus élevé, surveillance rapprochée, revue hebdomadaire."}
  ]
}
```

Les 9 cellules sont toujours présentes (`product_count = 0` si vide ; `run_id` `null` avant la première classification). `needs_attention` est vrai pour `AY`, `AZ` et `BZ` (forte valeur et demande peu prévisible).

`ParetoData` : `{run_id, total_value, threshold_a, threshold_b, points: [{product: {id, reference, name}, consumption_value, value_share, cumulative_share, abc_class}]}` triés par valeur décroissante.

Règles de calcul (`abc_xyz.py`) : période = les `classification_months` derniers mois **complets** ; ABC sur la valeur consommée triée par ordre décroissant (part cumulée ≤ seuil A → A, ≤ seuil B → B, sinon C ; le premier produit avec une valeur est toujours A, un produit sans valeur toujours C) ; XYZ sur le CV de la demande **mensuelle**, mois antérieurs à la création du produit exclus (aucune demande → Z, « aucune demande ») ; profil Syntetos–Boylan sur la demande **hebdomadaire** (ADI 1,32, CV² 0,49). Une alerte `CLASS_CHANGE` est ouverte (ou mise à jour si elle est déjà ouverte) quand la cellule d'un produit change et que l'ancienne ou la nouvelle classe est A.

---

## 12. Rapports — `reports/`

Cahier §5.8. Le format est choisi par `?format=` (renderers DRF personnalisés) : `json` (défaut, aperçu), `pdf` (ReportLab, A4 paysage, `application/pdf`), `xlsx` (openpyxl, `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`). Les fichiers sont envoyés avec `Content-Disposition: attachment; filename="etat-du-stock-2026-12-24.pdf"` (date de génération, fuseau `Africa/Nouakchott`). Un même constructeur (`apps/reports/selectors.py`) produit les données ; les trois formats les rendent.

| Méthode | Chemin | Rôles | Paramètres | Contenu | Codes |
|---|---|---|---|---|---|
| GET | `reports/stock-state/` | Tous | `format`, `category`, `supplier`, `stock_status` (`ok,low,out`) | Par produit actif : référence, nom, catégorie, fournisseur, quantité, seuil, prix, valeur, état ; totaux (produits, valeur, ruptures, stocks faibles) ; répartition par catégorie ; graphique « Valeur du stock par catégorie » (PDF) | 200 ; 400 (filtre ou format inconnu) |
| GET | `reports/product-performance/` | Tous | `format`, `date_from`, `date_to` (défaut : les 90 jours jusqu'à aujourd'hui), `category`, `supplier`, `abc_class` (A, B, C) | Par produit actif : demande (unités, valeur), stock moyen, rotation, stock actuel, couverture (jours), jours de rupture, classe ABC/XYZ de la dernière classification ; répartition par catégorie ; graphiques « Demande par jour / semaine / mois » et « 10 produits les plus demandés » (PDF) | 200 ; 400 (dates incohérentes, dans le futur, période > 3 ans, format inconnu) |
| GET | `reports/movements/` | Tous | `format`, `date_from`, `date_to` (obligatoires), `movement_type`, `reason`, `product`, `category`, `created_by` | Mouvements de la période par date (quantité signée, stock après, fournisseur / commande, auteur, commentaire) ; totaux par type et sorties par motif ; graphique « Entrées et sorties » (PDF) | 200 ; 400 (dates manquantes ou incohérentes, période > 3 ans, format inconnu, fichier trop long) |

Plusieurs valeurs d'un filtre sont séparées par des virgules (`?category=1,3`) ; un identifiant inconnu est un 400 sur le champ (« Catégorie inconnue : 9. »). `created_by` n'accepte que les personnes qui ont saisi des mouvements (la liste « Saisi par ») : tout autre identifiant reçoit la même réponse qu'un identifiant inconnu. Dans le fichier Excel, tout texte est enregistré comme texte (jamais comme formule). Un `format` inconnu renvoie **400** `validation_error` (`errors.format` : « Format inconnu : choisissez json, pdf ou xlsx. »), grâce à une classe de négociation de contenu personnalisée (DRF renverrait 404). Toute erreur est rendue en JSON, même quand un fichier était demandé.

Définitions (rappelées dans chaque fichier) : **demande** = sorties `SALE` et `INTERNAL_USE`, valorisées au prix unitaire actuel ; **stock moyen** = moyenne des stocks de fin de journée (à partir de la création du produit) ; **rotation** = demande ÷ stock moyen ; **couverture** = stock actuel ÷ demande moyenne par jour de la période ; **jours de rupture** = jours où le stock a été nul à un moment de la journée. La colonne « Classe » (cellule ABC/XYZ, ex. `AX`, vide pour un produit pas encore classé) et le filtre `abc_class` viennent de la dernière classification ; la précision des prévisions s'ajoute avec le module de prévision.

Limites (exports synchrones) : période de 3 ans au plus ; l'aperçu JSON contient les 200 premières lignes (`row_count`, `rows_truncated`) ; un PDF au plus 5 000 lignes, un fichier Excel 100 000 (écrit en continu) — au-delà, 400 sur `format` (« Trop de lignes pour un PDF : 12 345 lignes, 5 000 au plus. Réduisez la période, filtrez, ou téléchargez le fichier Excel. », vérifié pour les trois rapports avant de charger les lignes).

Réponse JSON commune :

```json
{
  "slug": "etat-du-stock", "title": "État du stock",
  "description": "Quantité, valeur et état de chaque produit actif, à l'instant de la génération.",
  "company_name": "Comptoir Ennour", "currency": "MRU",
  "generated_at": "2026-12-24T14:05:00+00:00",
  "period": null,
  "filters": [{"label": "États", "value": "Stock faible, Rupture"}],
  "totals": [{"key": "stock_value", "label": "Valeur du stock", "kind": "money", "value": "4835120.00"}],
  "table": {
    "key": "products", "title": "Produits",
    "columns": [{"key": "reference", "label": "Référence", "kind": "code", "choices": null},
                {"key": "status", "label": "État", "kind": "choice", "choices": {"ok": "En stock", "low": "Stock faible", "out": "Rupture"}}],
    "rows": [{"reference": "ALI-012", "status": "low"}],
    "row_count": 16, "rows_truncated": false, "empty": "Aucun produit actif pour ces filtres."
  },
  "sections": [{"key": "categories", "title": "Par catégorie", "columns": [], "rows": [], "row_count": 8, "rows_truncated": false, "empty": "…"}],
  "notes": ["Valeur = quantité × prix unitaire actuel."]
}
```

`kind` dit comment afficher une valeur : `text`, `code`, `int`, `signed_int`, `money` (texte « 1234.50 »), `decimal` (« 2.4 »), `percent` (part « 0.4250 »), `date`, `datetime`, `choice` (code + `choices`). L'aperçu de l'interface affiche exactement `table.columns` / `table.rows`, qui sont aussi ceux du fichier généré.

---

## 13. Système

Cahier §4 (« Gérer les paramètres du système »), §7 (« Traçabilité »).

| Méthode | Chemin | Rôles | Paramètres / corps | Réponse | Codes |
|---|---|---|---|---|---|
| GET | `settings/` | Admin | — | `SystemSettings` (toutes les colonnes du § 2.14 de l'ERD) | 200 ; 403 |
| PATCH | `settings/` | Admin | sous-ensemble des champs | `SystemSettings` | 200 ; 400 (contraintes croisées : `abc_threshold_a < abc_threshold_b`, somme des poids = 1…) ; 403 |
| GET | `settings/public/` | Tous | — | `{company_name, currency, timezone, forecast_horizon_weeks, working_days, working_hours_start, working_hours_end}` — `timezone` vient du réglage serveur `TIME_ZONE` (`Africa/Nouakchott`) | 200 |
| GET | `audit-logs/` | Admin | `actor`, `action`, `target_type`, `target_id`, `date_from`, `date_to` ; `search` (`target_repr`) ; `ordering` (`created_at`, défaut `-created_at`) | paginée `AuditLog` | 200 ; 403 |
| GET | `audit-logs/{id}/` | Admin | — | `AuditLog` + `change_rows` | 200 ; 403 ; 404 |
| GET | `notifications/summary/` | Tous | — | `NotificationSummary` | 200 |
| GET | `health/` | Public | — | `{status, database, redis}` | 200 ; 503 |

Hors base `/api/v1/` : `GET /api/schema/` (OpenAPI 3) et `GET /api/docs/` (Swagger UI) — publics en développement, réservés aux administrateurs en production ; `/admin/` (admin Django, `is_staff`).

`AuditLog` : `{id, actor: {id, full_name} | null, action, action_display, target_type, target_type_display, target_id, target_repr, changes, ip, created_at}` — `target_type_display` est le nom français du modèle (« Produit », « Commande fournisseur »). Le détail ajoute `change_rows: [{field, label, before, after}]` : `changes` en français, prêt à afficher (identifiants et codes remplacés par les noms et libellés, dates et nombres au format fr-FR ; `before` vaut `null` quand l'entrée enregistre une valeur et non un changement).

`NotificationSummary` (cloche de l'en-tête, interrogée toutes les 60 s) — les compteurs portent sur toutes les alertes ouvertes, `items` sur les 20 plus récentes ; les anomalies `HIGH` au statut `NEW` donnent `new_high_risk_anomalies_count` et des éléments `ANOMALY`. Le badge de la cloche affiche `open_alerts_count + new_high_risk_anomalies_count`, avec le détail des deux dans la liste ; le badge « Alertes » de la barre latérale affiche `open_alerts_count` — les deux nombres se recoupent :

```json
{
  "open_alerts_count": 9, "out_of_stock_count": 2, "low_stock_count": 7,
  "new_high_risk_anomalies_count": 2,
  "items": [
    {"kind": "ALERT", "id": 77, "severity": "warning", "title": "Stock faible",
     "message": "Riz parfumé 5 kg : 42 unités (seuil 50).", "created_at": "2026-12-21T16:30:00+00:00",
     "link": "/produits/12"},
    {"kind": "ANOMALY", "id": 401, "severity": "danger", "title": "Anomalie à risque élevé",
     "message": "Sortie de 140 unités hors heures ouvrées.", "created_at": "2026-12-21T02:06:12+00:00",
     "link": "/anomalies/401"}
  ]
}
```

---

## 14. Routes BFF Next.js

Servies par Next.js (`frontend/src/app/api/…`), appelées par le navigateur. Elles ne font pas partie de l'API Django mais en conditionnent l'usage.

| Méthode | Chemin | Rôle | Réponse | Codes |
|---|---|---|---|---|
| POST | `/api/auth/login` | Appelle `auth/login/`, pose les cookies `ss_access` et `ss_refresh` (httpOnly, Secure, SameSite=Lax, `Path=/`) | `{user: UserMe}` (sans jeton) | 200 ; 400 ; 401 ; 429 (relais Django) |
| POST | `/api/auth/logout` | Appelle `auth/logout/`, efface les cookies | — | 204 |
| POST | `/api/auth/refresh` | Appelle `auth/refresh/`, remplace les cookies | `{ok: true}` | 200 ; 401 (cookies effacés) |
| POST | `/api/auth/change-password` | Appelle `auth/change-password/` (qui révoque tous les jetons), puis reconnecte la session courante avec le nouveau mot de passe et remplace les cookies | — | 204 ; 400 ; 401 ; 429 (relais Django) |
| * | `/api/backend/[...path]` | Proxy vers `/api/v1/<path>/` avec `Authorization: Bearer <ss_access>` ; un jeton d'accès expiré est d'abord renouvelé ; en cas de 401, rafraîchit une fois puis rejoue la requête. Les chemins `auth/login`, `auth/refresh`, `auth/logout` et `auth/change-password` sont refusés (404) : les jetons ne passent que par les routes `/api/auth/*` | réponse Django relayée (corps, statut, `Content-Type`, `Content-Disposition`, `Retry-After`) | statut Django ; 401 si le rafraîchissement échoue (cookies effacés) ; 403 `permission_denied` si l'en-tête `Origin` d'une requête d'écriture n'est pas celui de l'application ; 503 si l'API ne répond pas |

Toutes les routes `POST` ci-dessus et toute requête d'écriture (`POST`, `PUT`, `PATCH`, `DELETE`) vers `/api/backend/*` exigent un en-tête `Origin` égal à l'origine de l'application (`APP_URL`) : avec les cookies `SameSite=Lax`, c'est la protection CSRF. Plusieurs requêtes simultanées avec un jeton expiré partagent un seul appel à `auth/refresh/` (la rotation met l'ancien jeton en liste noire).

---

## 15. Matrice des autorisations

✅ autorisé · 👁 lecture seule · ❌ 403.

| Ressource | Admin | Gestionnaire |
|---|:-:|:-:|
| `auth/*` (sa propre session et son compte) | ✅ | ✅ |
| `users/*` | ✅ | ❌ |
| `categories/`, `suppliers/`, `products/` (+ sous-routes) | ✅ | 👁 |
| `movements/` (création, lecture) | ✅ | ✅ |
| `purchase-orders/` (création, modification, réception par ligne, annulation) | ✅ | ✅ |
| `alerts/` (lecture, clôture `CLASS_CHANGE`) | ✅ | ✅ |
| `dashboard/*` | ✅ | ✅ |
| `analytics/runs/` — `POST` | ✅ | ❌ |
| `analytics/runs/` — `GET` | ✅ | ✅ |
| `analytics/forecasts/*`, `analytics/classifications/*` | 👁 | 👁 |
| `analytics/recommendations/*` (lecture, `create-orders`, `dismiss`) | ✅ | ✅ |
| `analytics/anomalies/*` (lecture, `review`) | ✅ | ✅ |
| `reports/*` | ✅ | ✅ |
| `settings/` | ✅ | ❌ |
| `settings/public/`, `notifications/summary/` | ✅ | ✅ |
| `audit-logs/*` | ✅ | ❌ |

Cette matrice est vérifiée par le test paramétré `apps/core/tests/test_permissions_matrix.py::test_endpoint_role_matrix` (chaque endpoint × anonyme / Gestionnaire / Admin).

---

## 16. Index des endpoints et sections du cahier

Liste exhaustive (77 opérations, hors routes BFF). Rôles : `P` public, `T` tous (Admin et Gestionnaire), `A` Admin. Les codes communs du § 1.6 (401, 403, 404, 405, 429) s'ajoutent à chaque ligne.

| # | Méthode | Chemin | Rôles | Succès | Cahier |
|--:|---|---|:-:|:-:|---|
| 1 | POST | `auth/login/` | P | 200 | §5.1 Connexion sécurisée |
| 2 | POST | `auth/refresh/` | P | 200 | §5.1, §7 Sécurité |
| 3 | POST | `auth/logout/` | T | 204 | §5.1 Déconnexion |
| 4 | GET | `auth/me/` | T | 200 | §5.1 |
| 5 | PATCH | `auth/me/` | T | 200 | §5.1 Modification des informations du compte |
| 6 | POST | `auth/change-password/` | T | 204 | §5.1, §7 Sécurité |
| 7 | GET | `users/` | A | 200 | §4 Admin « Gérer les comptes utilisateurs » |
| 8 | POST | `users/` | A | 201 | §4, §5.1 Gestion des rôles |
| 9 | GET | `users/{id}/` | A | 200 | §4 |
| 10 | PATCH | `users/{id}/` | A | 200 | §4, §5.1 Gestion des rôles et des autorisations |
| 11 | DELETE | `users/{id}/` | A | 204 | §4 (désactivation) |
| 12 | POST | `users/{id}/set-password/` | A | 204 | §4, §5.1 |
| 13 | GET | `categories/` | T | 200 | §5.3 |
| 14 | POST | `categories/` | A | 201 | §5.3 Ajouter une catégorie |
| 15 | GET | `categories/{id}/` | T | 200 | §5.3 |
| 16 | PATCH | `categories/{id}/` | A | 200 | §5.3 Modifier une catégorie |
| 17 | DELETE | `categories/{id}/` | A | 204 / 200 | §5.3 Supprimer une catégorie |
| 18 | GET | `categories/{id}/products/` | T | 200 | §5.3 Consulter les produits d'une catégorie |
| 19 | GET | `suppliers/` | T | 200 | §5.4 Consulter la liste des fournisseurs |
| 20 | POST | `suppliers/` | A | 201 | §5.4 Ajouter un fournisseur |
| 21 | GET | `suppliers/{id}/` | T | 200 | §5.4 |
| 22 | PATCH | `suppliers/{id}/` | A | 200 | §5.4 Modifier un fournisseur |
| 23 | DELETE | `suppliers/{id}/` | A | 204 / 200 | §5.4 Supprimer un fournisseur |
| 24 | GET | `suppliers/{id}/supply-history/` | T | 200 | §5.4 Historique des approvisionnements |
| 25 | GET | `suppliers/{id}/lead-time-stats/` | T | 200 | §6.2 Délai de livraison |
| 26 | GET | `products/` | T | 200 | §5.2 Liste, recherche, classement par catégorie ; §4 Gestionnaire « Consulter les quantités disponibles » |
| 27 | POST | `products/` | A | 201 | §5.2 Ajouter un produit |
| 28 | GET | `products/{id}/` | T | 200 | §5.2 Informations détaillées |
| 29 | PATCH | `products/{id}/` | A | 200 | §5.2 Modifier un produit ; §5.4 Associer les produits à leurs fournisseurs |
| 30 | DELETE | `products/{id}/` | A | 204 / 200 | §5.2 Supprimer un produit |
| 31 | GET | `products/{id}/movements/` | T | 200 | §5.5 Historique des opérations |
| 32 | GET | `products/{id}/insights/` | T | 200 | §4 Gestionnaire « Consulter les analyses des produits » |
| 33 | GET | `products/{id}/stock-history/` | T | 200 | §5.7 Graphiques ; §6.2 |
| 34 | GET | `movements/` | T | 200 | §5.5, §5.8 Historique et filtre par période ; §4 Admin « Consulter l'ensemble des mouvements » |
| 35 | POST | `movements/` | T | 201 | §5.5 Entrées et sorties ; §7 Fiabilité |
| 36 | GET | `movements/{id}/` | T | 200 | §5.5, §10 Opérations vérifiables |
| 37 | PUT / PATCH / DELETE | `movements/{id}/` | — | 405 | §10 Opérations vérifiables (immuabilité) |
| 38 | GET | `movements/authors/` | T | 200 | §5.8 Filtre par responsable |
| 39 | GET | `purchase-orders/` | T | 200 | §6.2 Commandes en attente ; §5.4 |
| 40 | POST | `purchase-orders/` | T | 201 | §6.2 |
| 41 | GET | `purchase-orders/{id}/` | T | 200 | §6.2 |
| 42 | PATCH | `purchase-orders/{id}/` | T | 200 | §6.2 |
| 43 | POST | `purchase-orders/{id}/receive/` | T | 200 | §5.5 Entrées (quantité par ligne, date de réception, fournisseur) |
| 44 | POST | `purchase-orders/{id}/cancel/` | T | 200 | §6.2 |
| 45 | GET | `alerts/` | T | 200 | §5.6 Historique des alertes ; §4 Gestionnaire « Recevoir les alertes » |
| 46 | GET | `alerts/{id}/` | T | 200 | §5.6 |
| 47 | POST | `alerts/{id}/resolve/` | T | 200 | §5.6, §6.4 (changement de classe) |
| 48 | GET | `dashboard/summary/` | T | 200 | §5.7 KPI, dernières opérations, résumé intelligent ; §5.6 ; §6.2 |
| 49 | GET | `dashboard/movements-chart/` | T | 200 | §5.7 Graphiques des mouvements |
| 50 | GET | `dashboard/top-products/` | T | 200 | §5.7 Produits les plus / moins demandés |
| 51 | GET | `analytics/runs/` | T | 200 | §7 Traçabilité ; §10 |
| 52 | POST | `analytics/runs/` | A | 202 | §6 (exécution des modules) ; §7 Performance |
| 53 | GET | `analytics/runs/{id}/` | T | 200 | §6, §7 |
| 54 | GET | `analytics/forecasts/` | T | 200 | §6.1 |
| 55 | GET | `analytics/forecasts/overview/` | T | 200 | §6.1 ; §7 Précision |
| 55a | GET | `analytics/forecasts/summary/` | T | 200 | §6.1 ; §7 Précision (comparaison avec la référence naïve) |
| 56 | GET | `analytics/forecasts/by-product/{product_id}/` | T | 200 | §6.1 Graphiques, comparaison prévision / réel, tendances |
| 57 | GET | `analytics/recommendations/` | T | 200 | §6.2 |
| 58 | GET | `analytics/recommendations/summary/` | T | 200 | §6.2 Budget, priorités |
| 59 | GET | `analytics/recommendations/{id}/` | T | 200 | §6.2 |
| 60 | POST | `analytics/recommendations/create-orders/` | T | 201 | §6.2 ; §3 Recommandations (une commande par fournisseur) |
| 61 | POST | `analytics/recommendations/{id}/dismiss/` | T | 200 | §6.2 ; §7 Traçabilité des décisions |
| 62 | GET | `analytics/anomalies/` | T | 200 | §6.3 ; §4 Admin « Consulter les anomalies » |
| 63 | GET | `analytics/anomalies/{id}/` | T | 200 | §6.3 Détails pour vérification |
| 64 | POST | `analytics/anomalies/{id}/review/` | T | 200 | §6.3 ; §4 Gestionnaire « Vérifier les mouvements inhabituels » |
| 65 | GET | `analytics/classifications/` | T | 200 | §6.4 Tableau, surveillance particulière |
| 66 | GET | `analytics/classifications/matrix/` | T | 200 | §6.4 Matrice |
| 67 | GET | `analytics/classifications/pareto/` | T | 200 | §6.4 Valeur de consommation |
| 68 | GET | `reports/stock-state/` | T | 200 | §5.8 État du stock, export PDF / Excel |
| 69 | GET | `reports/product-performance/` | T | 200 | §5.8 Performances des produits |
| 70 | GET | `reports/movements/` | T | 200 | §5.8 Historique des entrées et sorties |
| 71 | GET | `settings/` | A | 200 | §4 Admin « Gérer les paramètres du système » |
| 72 | PATCH | `settings/` | A | 200 | §4 |
| 73 | GET | `settings/public/` | T | 200 | §5.7 (devise, nom de l'entreprise) |
| 74 | GET | `audit-logs/` | A | 200 | §7 Traçabilité |
| 75 | GET | `audit-logs/{id}/` | A | 200 | §7 Traçabilité |
| 76 | GET | `notifications/summary/` | T | 200 | §4 Gestionnaire « Recevoir les alertes » ; §6.3 Générer des alertes |
| 77 | GET | `health/` | P | 200 | §7 Fiabilité (supervision) |
