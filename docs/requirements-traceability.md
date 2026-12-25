# Matrice de traçabilité des exigences — SmartStock

> Chaque exigence du cahier des charges (`docs/cahier-des-charges.md`) est reliée à
> l'entité qui la porte, aux endpoints qui l'exposent, à la page qui l'affiche et aux
> tests qui la vérifieront. Les noms sont ceux de `docs/uml/class-diagram.md`,
> `docs/database/erd.md`, `docs/api/endpoints.md` (chemins relatifs à `/api/v1/`),
> `docs/uml/use-cases.md` (`UC-xx`) et `frontend/CLAUDE.md` (pages).

## Conventions

- **Tests backend** : `apps/<app>/tests/<fichier>.py::<test>` (pytest, pytest-django, factory-boy, time-machine).
- **Tests frontend** : `src/features/<domaine>/<fichier>.test.tsx` (Vitest, Testing Library, MSW).
- **Tests E2E** : `e2e/<fichier>.spec.ts › <titre>` (Playwright, backend réel et données de démonstration ; chaque test vérifie l'absence d'erreur console).
- **Matrice des rôles** : `apps/core/tests/test_permissions_matrix.py::test_endpoint_role_matrix` vérifie chaque endpoint × anonyme (401) / Gestionnaire / Admin (autorisé ou 403). Notée **[RÔLES]** ci-dessous.
- « — » : sans objet (exigence d'organisation, de documentation ou purement serveur).

---

## 1. Acteurs du système (§4)

### 1.1 Administrateur

| ID | Exigence | Entité(s) | Endpoint(s) | Page(s) | Test(s) |
|---|---|---|---|---|---|
| ACT-A1 | Gérer les comptes utilisateurs (UC-05) | `User`, `AuditLog` | `users/` (CRUD, DELETE = désactivation), `users/{id}/set-password/` | `/utilisateurs` | `apps/accounts/tests/test_users_api.py::test_admin_creates_user_with_role`, `::test_delete_deactivates_and_revokes_tokens`, `::test_cannot_deactivate_last_admin_409`, `::test_admin_sets_password` ; [RÔLES] ; `e2e/users.spec.ts › l'administrateur crée un gestionnaire et le désactive` |
| ACT-A2 | Ajouter, modifier et supprimer des produits (UC-06) | `Product` | `POST/PATCH/DELETE products/…` | `/produits/nouveau`, `/produits/[id]/modifier` | voir F-5.2-1 à F-5.2-3 |
| ACT-A3 | Gérer les catégories et les fournisseurs (UC-09, UC-11) | `Category`, `Supplier` | `categories/`, `suppliers/` (écriture Admin) | `/categories`, `/fournisseurs` | voir §5.3, §5.4 ; [RÔLES] |
| ACT-A4 | Consulter l'ensemble des mouvements de stock (UC-16) | `StockMovement` | `GET movements/` (tous utilisateurs, filtres) | `/mouvements` | `apps/inventory/tests/test_movements_api.py::test_list_all_users_movements_with_filters`, `::test_list_query_count` |
| ACT-A5 | Consulter les statistiques et les rapports (UC-21, UC-22) | — (agrégats) | `dashboard/*`, `reports/*` | `/tableau-de-bord`, `/rapports` | voir §5.7, §5.8 |
| ACT-A6 | Accéder aux prévisions et aux recommandations (UC-23, UC-24) | `Forecast`, `Recommendation` | `analytics/forecasts/*`, `analytics/recommendations/*` | `/previsions`, `/reapprovisionnement` | voir §6.1, §6.2 |
| ACT-A7 | Consulter les anomalies détectées (UC-27) | `Anomaly` | `analytics/anomalies/*` | `/anomalies` | voir §6.3 |
| ACT-A8 | Gérer les paramètres du système (UC-32) | `SystemSettings`, `AuditLog` | `GET/PATCH settings/`, `GET settings/public/` | `/parametres` | `apps/core/tests/test_settings_api.py::test_admin_updates_settings_and_audit_logged`, `::test_cross_field_validation` (`a < b`, poids = 1), `::test_manager_forbidden` ; `src/features/settings/settings-form.test.tsx` ; `e2e/settings.spec.ts › l'administrateur modifie le budget d'achat` |

### 1.2 Gestionnaire de stock

| ID | Exigence | Entité(s) | Endpoint(s) | Page(s) | Test(s) |
|---|---|---|---|---|---|
| ACT-G1 | Consulter la liste des produits (UC-07) | `Product` | `GET products/` | `/produits` | voir F-5.2-4 ; [RÔLES] (lecture autorisée, écriture 403) |
| ACT-G2 | Enregistrer les entrées et sorties de marchandises (UC-13, UC-14) | `StockMovement` | `POST movements/`, `POST purchase-orders/{id}/receive/` | panneau « Enregistrer un mouvement » (en-tête, fiche produit, ⌘K), `/commandes/[id]` | voir §5.5 |
| ACT-G3 | Consulter les quantités disponibles (UC-08) | `Product.quantity` | `GET products/`, `products/{id}/` (`quantity`, `stock_status`) | `/produits`, `/produits/[id]` | `apps/catalog/tests/test_products_api.py::test_quantity_and_stock_status_exposed` ; `e2e/products.spec.ts › le gestionnaire voit le stock et son statut` |
| ACT-G4 | Recevoir les alertes de stock faible (UC-19, UC-34) | `Alert` | `GET alerts/`, `GET notifications/summary/` | `/alertes`, cloche de l'en-tête, badge de la barre latérale | `apps/core/tests/test_notifications_api.py::test_summary_counts_open_alerts_and_high_risk_anomalies` ; `src/components/layout/notifications-bell.test.tsx` (interrogation toutes les 60 s) ; `e2e/alerts.spec.ts › une sortie qui passe sous le seuil fait apparaître l'alerte dans la cloche` |
| ACT-G5 | Consulter les prévisions de demande (UC-23) | `Forecast` | `analytics/forecasts/*` | `/previsions` | voir §6.1 ; [RÔLES] |
| ACT-G6 | Consulter les recommandations de réapprovisionnement (UC-24) | `Recommendation` | `analytics/recommendations/*` | `/reapprovisionnement` | voir §6.2 ; [RÔLES] |
| ACT-G7 | Vérifier les mouvements inhabituels (UC-27, UC-28) | `Anomaly` | `analytics/anomalies/{id}/`, `…/review/` | `/anomalies/[id]` | voir F-6.3-7 ; [RÔLES] |
| ACT-G8 | Consulter les analyses des produits (UC-08, UC-29) | `ProductClassification`, `Forecast`, `Recommendation`, `Anomaly` | `products/{id}/insights/`, `analytics/classifications/*` | `/produits/[id]`, `/classification` | `apps/catalog/tests/test_products_api.py::test_insights_returns_all_blocks_in_one_call`, `::test_insights_null_blocks_without_successful_run`, `::test_insights_query_count` |

---

## 2. Besoins fonctionnels (§5)

### 2.1 Authentification et gestion des utilisateurs (§5.1)

| ID | Exigence | Entité(s) | Endpoint(s) | Page(s) | Test(s) |
|---|---|---|---|---|---|
| F-5.1-1 | Connexion sécurisée (UC-01) | `User`, `OutstandingToken`, `AuditLog` | `POST auth/login/`, `POST auth/refresh/` ; BFF `/api/auth/login`, `/api/auth/refresh` | `/connexion` | `apps/accounts/tests/test_auth_api.py::test_login_success_returns_tokens_and_logs`, `::test_login_wrong_password_401_and_logs_failure`, `::test_login_inactive_user_401`, `::test_login_throttled_after_5_attempts_429`, `::test_refresh_rotates_and_blacklists_old` ; `src/app/api/auth/login/route.test.ts` (cookies httpOnly, aucun jeton dans le corps) ; `src/app/api/backend/proxy.test.ts` (rafraîchissement unique sur 401) ; `e2e/auth.spec.ts › connexion administrateur`, `› connexion gestionnaire`, `› identifiants invalides` |
| F-5.1-2 | Déconnexion (UC-02) | `BlacklistedToken`, `AuditLog` | `POST auth/logout/` ; BFF `/api/auth/logout` | menu utilisateur | `apps/accounts/tests/test_auth_api.py::test_logout_blacklists_refresh` ; `e2e/auth.spec.ts › déconnexion puis retour impossible sans reconnexion` |
| F-5.1-3 | Gestion des rôles et des autorisations | `User.role` (`ADMIN`, `MANAGER`) | `POST/PATCH users/` (`role`) ; classes `IsAdmin`, `IsAdminOrReadOnly`, `IsAuthenticatedStaff` | `/utilisateurs` | `apps/accounts/tests/test_users_api.py::test_change_role` ; `apps/core/tests/test_permissions.py` (chaque classe) ; [RÔLES] |
| F-5.1-4 | Modification des informations du compte (UC-03, UC-04) | `User` | `GET/PATCH auth/me/`, `POST auth/change-password/` | `/compte` | `apps/accounts/tests/test_auth_api.py::test_me_patch_profile`, `::test_me_cannot_change_role_or_email`, `::test_change_password_wrong_current_400`, `::test_change_password_revokes_refresh_tokens` ; `src/features/account/profile-form.test.tsx` ; `e2e/account.spec.ts › modifier son téléphone et son mot de passe` |
| F-5.1-5 | Protection de l'accès aux fonctionnalités selon le rôle | — | toutes (permissions DRF) ; `src/proxy.ts` | barre latérale par rôle, pages Admin | [RÔLES] ; `src/components/layout/sidebar.test.tsx` (entrées Administration masquées au gestionnaire) ; `src/proxy.test.ts` (redirection `/connexion?next=`) ; `e2e/auth.spec.ts › le gestionnaire ne peut pas ouvrir /utilisateurs, /parametres, /journal` |

### 2.2 Gestion des produits (§5.2)

| ID | Exigence | Entité(s) | Endpoint(s) | Page(s) | Test(s) |
|---|---|---|---|---|---|
| F-5.2-1 | Ajouter un nouveau produit (UC-06) | `Product`, `StockMovement` (stock initial `ADJUSTMENT`) | `POST products/` | `/produits/nouveau` | `apps/catalog/tests/test_products_api.py::test_create_product`, `::test_duplicate_reference_400`, `::test_archived_category_400` ; `apps/catalog/tests/test_services.py::test_initial_quantity_creates_adjustment_movement` ; `src/features/catalog/product-form.test.tsx` (erreurs API sur les bons champs) ; `e2e/products.spec.ts › créer un produit, le modifier et l'archiver` |
| F-5.2-2 | Modifier les informations d'un produit | `Product` | `PATCH products/{id}/` | `/produits/[id]/modifier` | `apps/catalog/tests/test_products_api.py::test_update_product`, `::test_quantity_not_writable_400` |
| F-5.2-3 | Supprimer un produit | `Product` (`is_active`) | `DELETE products/{id}/` | `/produits/[id]` (menu « Archiver », dialogue de confirmation) | `apps/catalog/tests/test_services.py::test_delete_without_history_is_hard_delete`, `::test_delete_with_history_archives`, `::test_delete_with_stock_or_pending_order_409` ; `e2e/products.spec.ts › créer un produit, le modifier et l'archiver` |
| F-5.2-4 | Consulter la liste des produits | `Product` | `GET products/` (paginée) | `/produits` | `apps/catalog/tests/test_products_api.py::test_list_paginated_format`, `::test_list_query_count` ; `src/components/data-table/data-table.test.tsx`, `src/features/catalog/products-view.test.tsx` (état de l'URL ↔ paramètres DRF) |
| F-5.2-5 | Rechercher un produit par son nom ou sa référence | `Product` (index trigrammes) | `GET products/?search=` | `/produits` (recherche), palette ⌘K | `apps/catalog/tests/test_products_api.py::test_search_by_name_and_reference_case_insensitive` ; `src/components/layout/command-palette.test.tsx` ; `e2e/products.spec.ts › rechercher par référence` |
| F-5.2-6 | Classer les produits par catégorie | `Product.category` | `GET products/?category=`, `categories/{id}/products/` | `/produits` (filtre), `/categories` | `apps/catalog/tests/test_products_api.py::test_filter_by_category` |
| F-5.2-7 | Consulter les informations détaillées de chaque produit (UC-08) | `Product` + analyses | `GET products/{id}/`, `…/insights/`, `…/movements/`, `…/stock-history/` | `/produits/[id]` (onglets) | `apps/catalog/tests/test_products_api.py::test_detail_fields`, `::test_stock_history_from_quantity_after` ; `e2e/products.spec.ts › fiche produit : onglets et graphique de niveau de stock` |
| F-5.2-8 | Attributs : identifiant, nom, référence, description, catégorie, prix unitaire, quantité disponible, seuil minimal, fournisseur associé | `Product` (`id`, `name`, `reference`, `description`, `category`, `unit_price`, `quantity`, `min_threshold`, `supplier`) | `products/` (sérialiseurs) | formulaire et fiche produit | `apps/catalog/tests/test_models.py::test_product_constraints` (`quantity >= 0`, `unit_price >= 0`, référence unique insensible à la casse) ; `apps/catalog/tests/test_products_api.py::test_detail_fields` |

### 2.3 Gestion des catégories (§5.3)

| ID | Exigence | Entité(s) | Endpoint(s) | Page(s) | Test(s) |
|---|---|---|---|---|---|
| F-5.3-1 | Ajouter une catégorie (UC-09) | `Category` | `POST categories/` | `/categories` | `apps/catalog/tests/test_categories_api.py::test_create`, `::test_duplicate_name_case_insensitive_400` |
| F-5.3-2 | Modifier une catégorie | `Category` | `PATCH categories/{id}/` | `/categories` | `apps/catalog/tests/test_categories_api.py::test_update` |
| F-5.3-3 | Supprimer une catégorie | `Category` (`is_active`) | `DELETE categories/{id}/` | `/categories` (dialogue de confirmation) | `apps/catalog/tests/test_categories_api.py::test_delete_empty_204`, `::test_delete_with_archived_products_archives_200`, `::test_delete_with_active_products_409_message_gives_count` |
| F-5.3-4 | Consulter les produits appartenant à une catégorie (UC-10) | `Category`, `Product` | `GET categories/{id}/products/`, `product_count` | `/categories` | `apps/catalog/tests/test_categories_api.py::test_products_of_category`, `::test_product_count_annotation` ; `e2e/categories.spec.ts › voir les produits d'une catégorie` |

### 2.4 Gestion des fournisseurs (§5.4)

| ID | Exigence | Entité(s) | Endpoint(s) | Page(s) | Test(s) |
|---|---|---|---|---|---|
| F-5.4-1 | Ajouter un fournisseur (UC-11) | `Supplier` | `POST suppliers/` | `/fournisseurs` | `apps/catalog/tests/test_suppliers_api.py::test_create`, `::test_phone_format_validation` |
| F-5.4-2 | Modifier les informations d'un fournisseur | `Supplier` | `PATCH suppliers/{id}/` | `/fournisseurs/[id]` | `apps/catalog/tests/test_suppliers_api.py::test_update` |
| F-5.4-3 | Supprimer un fournisseur | `Supplier` (`is_active`) | `DELETE suppliers/{id}/` | `/fournisseurs/[id]` | `apps/catalog/tests/test_suppliers_api.py::test_delete_rules` (204 / 200 archivé / 409 commandes en attente) |
| F-5.4-4 | Consulter la liste des fournisseurs (UC-12) | `Supplier` | `GET suppliers/` | `/fournisseurs` | `apps/catalog/tests/test_suppliers_api.py::test_list_with_counts_query_count` |
| F-5.4-5 | Associer les produits à leurs fournisseurs | `Product.supplier` (FK obligatoire) | `POST/PATCH products/` (`supplier`), `GET products/?supplier=` | formulaire produit, `/fournisseurs/[id]` (produits fournis) | `apps/catalog/tests/test_products_api.py::test_change_supplier`, `::test_filter_by_supplier` |
| F-5.4-6 | Consulter l'historique des approvisionnements par fournisseur | `StockMovement` (`IN`, `supplier`), `PurchaseOrder`, `PurchaseOrderLine` | `GET suppliers/{id}/supply-history/`, `…/lead-time-stats/` | `/fournisseurs/[id]` | `apps/inventory/tests/test_purchase_orders.py::test_lead_time_stats_with_known_values`, `::test_lead_time_falls_back_to_the_declared_delay`, `::test_lead_time_without_any_order` ; `apps/inventory/tests/test_purchase_orders_api.py::test_supply_history_lists_the_supplier_entries`, `::test_lead_time_stats_endpoint` ; `e2e/orders.spec.ts › une commande à deux lignes, reçue en deux fois` (historique et délai mesuré sur la fiche fournisseur) |

### 2.5 Gestion des mouvements de stock (§5.5)

| ID | Exigence | Entité(s) | Endpoint(s) | Page(s) | Test(s) |
|---|---|---|---|---|---|
| F-5.5-E1 | Entrées : enregistrer les nouvelles quantités reçues (UC-13, UC-18) | `StockMovement` (`IN`, `purchase_order_line`), `PurchaseOrderLine.quantity_received` | `POST movements/`, `POST purchase-orders/{id}/receive/` (quantité par ligne) | panneau « Enregistrer un mouvement », `/commandes/[id]` | `apps/inventory/tests/test_record_movement.py::test_in_increases_quantity` ; `apps/inventory/tests/test_purchase_orders.py::test_partial_then_full_reception`, `::test_over_reception_is_refused_and_nothing_is_saved`, `::test_cancel_after_a_partial_reception_keeps_what_was_received` ; `apps/inventory/tests/test_purchase_orders_api.py::test_receive_partially_then_completely`, `::test_receive_errors` ; `src/features/orders/receive-sheet.test.tsx` ; `e2e/movements.spec.ts › enregistrer une entrée` ; `e2e/orders.spec.ts › une commande à deux lignes, reçue en deux fois`, `› le gestionnaire crée et réceptionne une commande` |
| F-5.5-E2 | Entrées : enregistrer la date de réception | `StockMovement.occurred_at` (≤ 7 jours dans le passé), `PurchaseOrder.received_at` | idem (`occurred_at`, `received_at`) | idem (date-heure, défaut maintenant) | `apps/inventory/tests/test_movements_api.py::test_occurred_at_future_400`, `::test_occurred_at_too_old_400` ; `apps/inventory/tests/test_purchase_orders.py::test_partial_then_full_reception` (`received_at`), `::test_reception_before_the_order_date_is_refused`, `::test_a_reception_may_follow_its_order_in_the_same_minute` ; `src/features/orders/schemas.test.ts` ; `src/components/time-field.test.tsx` (heure sur 24 h) |
| F-5.5-E3 | Entrées : associer l'entrée à un fournisseur | `StockMovement.supplier` (CK `movement_in_valid`), `PurchaseOrder.supplier` | `POST movements/` (`supplier` obligatoire pour `IN`), `POST purchase-orders/` (produits du fournisseur de la commande) | idem | `apps/inventory/tests/test_movements_api.py::test_in_requires_supplier`, `::test_supplier_forbidden_for_out` ; `apps/inventory/tests/test_models.py::test_db_check_constraints_by_type` ; `apps/inventory/tests/test_purchase_orders.py::test_product_of_another_supplier_is_refused`, `::test_duplicate_product_is_refused` ; `apps/inventory/tests/test_purchase_orders_api.py::test_create_validation_errors_point_at_the_line` ; `src/features/orders/order-form.test.tsx` (produits du fournisseur seulement) |
| F-5.5-E4 | Entrées : mettre à jour automatiquement la quantité disponible | `Product.quantity`, `StockMovement.quantity_after` | effet de `record_movement` | quantité affichée partout | `apps/inventory/tests/test_record_movement.py::test_quantity_equals_sum_of_movements` (propriété sur une suite aléatoire de mouvements), `::test_quantity_after_stored` |
| F-5.5-S1 | Sorties : enregistrer les quantités retirées (UC-14) | `StockMovement` (`OUT`, `reason`) | `POST movements/` | panneau « Enregistrer un mouvement » (en-tête, fiche produit, ⌘K) | `apps/inventory/tests/test_record_movement.py::test_out_decreases_quantity`, `apps/inventory/tests/test_movements_api.py::test_out_requires_reason` ; `src/features/movements/movement-sheet.test.tsx` |
| F-5.5-S2 | Sorties : vérifier la disponibilité avant toute sortie | `Product` (verrou `SELECT FOR UPDATE`), `InsufficientStockError` | `POST movements/` → 409 | panneau : « Disponible : 42 », blocage au-delà | `apps/inventory/tests/test_record_movement.py::test_out_larger_than_stock_rejected_nothing_saved`, `::test_concurrent_outs_never_go_negative` (deux transactions, `transaction=True`), `::test_negative_adjustment_beyond_stock_409` ; `src/features/movements/movement-sheet.test.tsx` (blocage client) ; `e2e/movements.spec.ts › une sortie supérieure au stock est refusée avec un message clair` |
| F-5.5-S3 | Sorties : mettre à jour automatiquement le stock | `Product.quantity` | effet de `record_movement` | — | `apps/inventory/tests/test_record_movement.py::test_quantity_equals_sum_of_movements` |
| F-5.5-S4 | Sorties : enregistrer la date et le responsable de l'opération | `StockMovement.occurred_at`, `created_by`, `created_at` | `POST movements/` (`created_by` = utilisateur de la requête, non modifiable) | `/mouvements` (colonnes date, utilisateur) | `apps/inventory/tests/test_movements_api.py::test_created_by_is_request_user_and_not_writable` |
| F-5.5-S5 | Sorties : conserver l'historique des opérations | `StockMovement` (immuable, trigger), `AuditLog` | `GET movements/`, `products/{id}/movements/` ; `PUT/PATCH/DELETE movements/{id}/` → 405 | `/mouvements`, onglet Mouvements de la fiche | `apps/inventory/tests/test_movements_api.py::test_update_delete_405` ; `apps/inventory/tests/test_models.py::test_immutable_trigger_blocks_update_delete` ; `apps/inventory/tests/test_record_movement.py::test_audit_log_written_in_same_transaction` |
| F-5.5-X1 | Correction d'une erreur par ajustement commenté, par l'Administrateur ou le Gestionnaire (règle dérivée de §7 Fiabilité, §10) | `StockMovement` (`ADJUSTMENT`) | `POST movements/` | panneau « Enregistrer un mouvement » (dialogue de confirmation) | `apps/inventory/tests/test_movements_api.py::test_adjustment_requires_comment`, `::test_manager_can_record_adjustment` |

### 2.6 Alertes automatiques de stock (§5.6)

| ID | Exigence | Entité(s) | Endpoint(s) | Page(s) | Test(s) |
|---|---|---|---|---|---|
| F-5.6-1 | Détecter automatiquement les produits dont la quantité est ≤ seuil minimal (UC-35) | `Alert` (`LOW_STOCK`), UQ partielle `alert_one_open_per_type` | effet de `record_movement` ; `GET alerts/?status=open&type=LOW_STOCK` ; `products/?stock_status=low` | `/alertes`, `/produits` (filtre) | `apps/inventory/tests/test_alerts.py::test_quantity_equal_threshold_opens_low_stock`, `::test_quantity_above_threshold_no_alert`, `::test_single_open_alert_per_type`, `::test_alert_resolved_when_stock_rises` |
| F-5.6-2 | Signaler les produits en rupture de stock | `Alert` (`OUT_OF_STOCK`) | idem ; `products/?stock_status=out` | `/alertes`, badges « Rupture » | `apps/inventory/tests/test_alerts.py::test_zero_opens_out_of_stock_and_resolves_low_stock` |
| F-5.6-3 | Identifier les produits nécessitant un réapprovisionnement | `Alert`, `Recommendation` (`OPEN`) | `GET alerts/` (`open_recommendation_id`), `analytics/recommendations/?status=OPEN&due_before=` | `/alertes` (lien « Créer la commande »), `/reapprovisionnement` | `apps/analytics/tests/test_recommendations_api.py::test_alerts_carry_the_open_recommendation`, `::test_due_before_keeps_the_orders_to_place_by_then` ; `src/features/alerts/alerts-view.test.tsx` › orders through the open recommendation of the product, › opens the order form when the product has no open recommendation |
| F-5.6-4 | Afficher les alertes dans le tableau de bord | `Alert` | `dashboard/summary/` (`kpis.out_of_stock`, `kpis.low_stock`, `to_process.open_alerts`) | `/tableau-de-bord` (tuiles, panneau « À traiter ») | `apps/dashboard/tests/test_api.py::test_summary_lists_what_to_process` ; `e2e/dashboard.spec.ts › une tuile ouvre la liste filtrée` |
| F-5.6-5 | Permettre au gestionnaire de consulter l'historique des alertes (UC-19) | `Alert` (`resolved_at`, `resolved_by`) | `GET alerts/?status=resolved`, filtres type / produit / dates | `/alertes` (onglet historique) | `apps/inventory/tests/test_alerts_api.py::test_filter_open_resolved_and_dates`, `::test_resolve_class_change_only` |

### 2.7 Tableau de bord et statistiques (§5.7)

Endpoint principal : `GET dashboard/summary/` ; page : `/tableau-de-bord` (UC-21). Test de bout en bout commun : `e2e/dashboard.spec.ts › l'administrateur arrive sur le tableau de bord, avec les chiffres de l'API` (et le gestionnaire) ; accessibilité clair et sombre dans le même fichier ; `src/features/dashboard/dashboard-view.test.tsx`.

| ID | Exigence | Entité(s) | Endpoint(s) — champ | Page — zone | Test(s) |
|---|---|---|---|---|---|
| F-5.7-1 | Nombre total de produits | `Product` | `summary.kpis.active_products` | tuile « Produits actifs » | `apps/dashboard/tests/test_api.py::test_summary_kpis` |
| F-5.7-2 | Nombre de catégories | `Category` | `summary.kpis.categories` | tuile « Catégories » | idem |
| F-5.7-3 | Nombre de fournisseurs | `Supplier` | `summary.kpis.suppliers` | tuile « Fournisseurs » | idem |
| F-5.7-4 | Valeur totale du stock | `Product` (Σ `quantity × unit_price`) | `summary.kpis.stock_value` | tuile « Valeur du stock » (MRU) | `apps/dashboard/tests/test_api.py::test_summary_kpis` (valeur et valeur d'il y a 30 jours) ; `src/lib/format.test.ts` (`12 345,50 MRU`) |
| F-5.7-5 | Nombre de produits en rupture | `Product` | `summary.kpis.out_of_stock` | tuile « En rupture » | `apps/dashboard/tests/test_api.py::test_summary_kpis` |
| F-5.7-6 | Nombre de produits en stock faible | `Product` | `summary.kpis.low_stock` | tuile « Stock faible » | idem |
| F-5.7-7 | Historique des dernières opérations | `StockMovement` | `summary.recent_movements` | « Dernières opérations » | `apps/dashboard/tests/test_api.py::test_summary_lists_the_latest_operations`, `::test_summary_query_count_does_not_grow` |
| F-5.7-8 | Graphiques représentant les mouvements de stock | `StockMovement` | `GET dashboard/movements-chart/?period=` | graphique « Mouvements de stock » + sélecteur de période | `apps/dashboard/tests/test_api.py::test_chart_by_day_over_7_days`, `::test_chart_by_week_and_by_month`, `::test_chart_compares_only_with_a_period_the_history_covers`, `::test_chart_refuses_an_unknown_period` ; `e2e/dashboard.spec.ts › la période change le graphique et les classements` |
| F-5.7-9 | Produits les plus demandés | `StockMovement` (`SALE`, `INTERNAL_USE`) | `GET dashboard/top-products/?order=most` | « Produits les plus demandés » | `apps/dashboard/tests/test_api.py::test_most_requested_products`, `::test_top_products_trend_by_week_and_by_month` |
| F-5.7-10 | Produits les moins demandés | idem | `GET dashboard/top-products/?order=least` | « Produits les moins demandés » | `apps/dashboard/tests/test_api.py::test_least_requested_products_keep_dormant_stock` |
| F-5.7-11 | Résumé des prévisions et des alertes intelligentes | `Forecast`, `Recommendation`, `Anomaly`, `Alert`, `AnalyticsRun` | `summary.forecast_summary`, `summary.to_process`, `summary.analytics_updated_at` | « Prévisions — 4 prochaines semaines », « À traiter », pied de page « Analyses mises à jour le… » | `apps/analytics/tests/test_forecasts_elsewhere.py::test_dashboard_lists_products_at_risk_before_their_next_delivery`, `::test_dashboard_forecast_is_null_before_any_forecast`, `::test_a_far_off_delivery_is_only_simulated_over_the_forecast_horizon` ; `apps/analytics/tests/test_recommendations_api.py::test_the_dashboard_lists_the_high_priority_orders` ; `apps/dashboard/tests/test_api.py` (anomalies : Phase 7 partie D) ; `src/features/dashboard/dashboard-view.test.tsx` › shows the forecast of the next weeks and the products at risk before delivery |

### 2.8 Gestion des rapports (§5.8)

| ID | Exigence | Entité(s) | Endpoint(s) | Page(s) | Test(s) |
|---|---|---|---|---|---|
| F-5.8-1 | Consulter l'historique des entrées et sorties | `StockMovement` | `GET movements/`, `GET reports/movements/` | `/mouvements`, `/rapports` | `apps/reports/tests/test_builders.py`::test_movements_rows_and_totals ; `apps/reports/tests/test_api.py::test_movements_preview_shows_the_first_rows` ; `src/features/reports/reports-view.test.tsx` |
| F-5.8-2 | Filtrer les mouvements par période | `StockMovement` (index `(movement_type, occurred_at)`) | `?date_from=&date_to=` sur `movements/` et `reports/movements/` | `/mouvements` (filtre période), `/rapports` (sélecteur de période) | `apps/inventory/tests/test_movements_api.py::test_date_range_inclusive`, `::test_date_from_after_date_to_400` ; `apps/reports/tests/test_builders.py`::test_movements_filters, `::test_performance_buckets_follow_the_period_length` ; `apps/reports/tests/test_api.py::test_invalid_queries_are_a_400_on_the_field` (période inversée, future, plus de 3 ans), `::test_three_years_exactly_are_accepted` ; `e2e/reports.spec.ts › une période trop longue est refusée avec un message clair` |
| F-5.8-3 | Générer des rapports sur l'état du stock | `Product` | `GET reports/stock-state/` | `/rapports` (carte « État du stock », aperçu) | `apps/reports/tests/test_builders.py`::test_stock_state_rows_and_totals, `::test_stock_state_filters`, `::test_stock_state_of_an_empty_shop` ; `apps/reports/tests/test_api.py::test_stock_state_json` ; `e2e/reports.spec.ts › l'aperçu montre le tableau du fichier, filtré` |
| F-5.8-4 | Analyser les performances des produits | `StockMovement`, `ProductClassification`, `Forecast` | `GET reports/product-performance/` | `/rapports` | `apps/reports/tests/test_builders.py`::test_product_performance (demande, stock moyen, rotation, couverture, jours de rupture), `::test_product_performance_by_category` ; `apps/reports/tests/test_api.py::test_performance_defaults_to_the_last_90_days` ; `apps/analytics/tests/test_classes_elsewhere.py::test_performance_report_has_the_class_column_and_filter`, `::test_performance_report_refuses_an_unknown_class` ; `apps/analytics/tests/test_forecasts_elsewhere.py::test_performance_report_shows_the_realized_forecast_accuracy` |
| F-5.8-5 | Exporter les rapports au format PDF ou Excel (UC-22) | — (`ReportData`) | `reports/*?format=pdf\|xlsx` (`Content-Disposition`) | `/rapports` (boutons « PDF », « Excel ») | `apps/reports/tests/test_renderers.py::test_stock_state_pdf`, `::test_performance_and_movements_pdfs`, `::test_many_categories_fit_the_pdf`, `::test_stock_state_workbook`, `::test_movements_workbook`, `::test_text_typed_by_a_user_never_becomes_a_formula` ; `apps/reports/tests/test_api.py::test_every_role_reads_every_report_in_every_format`, `::test_files_have_their_type_and_a_dated_name`, `::test_an_unknown_format_is_a_400`, `::test_every_report_refuses_a_file_too_long` ; `e2e/reports.spec.ts › chaque rapport se télécharge en PDF et en Excel`, `› « Exporter » télécharge l'état du stock en PDF` ; `e2e/smoke.spec.ts › téléchargement d'un rapport PDF` (Chromium, Firefox, WebKit) |

---

## 3. Fonctionnalités intelligentes (§6)

### 3.1 Prédiction de la demande (§6.1)

| ID | Exigence | Entité(s) | Endpoint(s) | Page(s) | Test(s) |
|---|---|---|---|---|---|
| F-6.1-1 | Analyser l'historique des sorties et des ventes | `StockMovement` (demande = `SALE` + `INTERNAL_USE`) → `DemandDataLoader.weekly_demand` | — (tâche `run_forecasts`) | — | `apps/analytics/tests/test_data.py::test_weekly_demand_excludes_loss_and_returns_and_fills_missing_weeks_with_zero` ; `apps/analytics/tests/test_forecasts.py::test_a_forecast_run_forecasts_every_product_for_the_horizon` |
| F-6.1-2 | Identifier les tendances de consommation | `Forecast` (Holt, ML avec indice de tendance) | `analytics/forecasts/by-product/{id}/` (`trend`) | `/previsions/[productId]` | `apps/analytics/tests/test_forecasting.py::test_holt_follows_a_linear_trend`, `::test_selection_picks_holt_on_a_clear_trend`, `::test_trend_compares_the_last_12_weeks_with_the_12_before` ; `apps/analytics/tests/test_forecasts.py::test_trend_and_seasonality_are_stored_with_the_forecast` |
| F-6.1-3 | Étudier l'évolution de la demande selon les périodes | `Forecast`, demande hebdomadaire / mensuelle | `…/by-product/{id}/` (`history`, `seasonality`), `dashboard/top-products/` (`trend`) | `/previsions/[productId]`, tableau de bord | `apps/analytics/tests/test_forecasting.py::test_seasonality_finds_the_peak_months`, `::test_seasonality_needs_a_year_of_history`, `::test_seasonal_naive_repeats_the_same_weeks_a_year_earlier`, `::test_selection_picks_the_seasonal_naive_on_a_yearly_pattern` ; `apps/analytics/tests/test_forecasts_api.py::test_product_forecast_has_the_chart_and_the_explanations` |
| F-6.1-4 | Prévoir les quantités des prochains jours ou semaines | `Forecast` (`horizon` 1–12, `predicted_qty`, `lower`, `upper`) | `analytics/forecasts/`, `…/overview/`, `…/by-product/{id}/` | `/previsions`, `/previsions/[productId]` | `apps/analytics/tests/test_forecasting.py::test_a_constant_series_is_predicted_exactly`, `::test_backtest_folds_never_train_on_future_weeks`, `::test_feature_rows_only_read_the_weeks_before`, `::test_backtest_scores_do_not_depend_on_weeks_after_the_series`, `::test_the_naive_baseline_is_used_when_no_model_beats_it`, `::test_intermittent_demand_limits_the_candidates_to_croston_and_baselines`, `::test_croston_and_sba_handle_an_intermittent_series`, `::test_an_ml_model_learns_a_trend_and_explains_its_features`, `::test_under_8_weeks_the_global_model_is_used_with_low_confidence` ; `apps/analytics/tests/test_forecasts.py::test_products_are_forecast_in_batches_chained_through_the_run`, `::test_a_batch_delivered_again_never_duplicates_forecasts`, `::test_all_runs_the_forecasts_after_the_classification`, `::test_the_horizon_parameter_is_validated_and_used` ; `apps/analytics/tests/test_forecasts_api.py::test_every_role_reads_forecasts`, `::test_only_an_admin_launches_forecasts`, `::test_overview_has_one_row_per_product`, `::test_overview_query_count_does_not_grow_with_products` ; `src/features/forecasts/forecasts.test.tsx` › ForecastsView (vue d'ensemble, filtres) |
| F-6.1-5 | Présenter les prévisions sous forme de graphiques | `Forecast` | `…/by-product/{id}/` | `/previsions/[productId]` (historique, prévision pointillée, bande 80 %), onglet Prévisions de la fiche | `src/features/forecasts/forecasts.test.tsx` › forecastPoints, ProductForecastContent ; `e2e/analytics.spec.ts` › lance les prévisions, la vue d'ensemble se remplit et un produit montre son graphique ; `e2e/a11y.spec.ts` › /previsions et la prévision d'un produit |
| F-6.1-6 | Comparer les prévisions avec les données réelles | `Forecast.actual_qty` (tâche `backfill_forecast_actuals`, UC-37) | `…/by-product/{id}/` (`past_forecasts`, `realized_accuracy`), `…/overview/` (`realized_wape`) | `/previsions`, `/previsions/[productId]` | `apps/analytics/tests/test_forecasts.py::test_actual_demand_is_filled_when_the_week_is_over`, `::test_realized_accuracy_uses_the_latest_forecast_of_each_week` ; `apps/analytics/tests/test_forecasts_api.py::test_product_forecast_shows_past_forecasts_against_the_real_demand` |
| F-6.1-R | Résultat : estimation de la demande pour anticiper les besoins | `Forecast` (intervalle, `explanation`, `is_low_confidence`) | `…/by-product/{id}/` (`disclaimer`) | mention « Estimation » sur chaque prévision | `apps/analytics/tests/test_forecasts_api.py::test_product_forecast_has_the_chart_and_the_explanations` (intervalle, explication, mention « Estimation »), `::test_every_role_reads_a_product_forecast` ; `apps/analytics/tests/test_forecasting.py::test_the_80_percent_interval_comes_from_the_residual_percentiles` |

### 3.2 Optimisation du réapprovisionnement (§6.2)

| ID | Exigence | Entité(s) | Endpoint(s) | Page(s) | Test(s) |
|---|---|---|---|---|---|
| F-6.2-1 | Calculer le seuil de réapprovisionnement selon la consommation et le délai de livraison | `Recommendation` (`safety_stock`, `reorder_point`, `lead_time_mean_days`, `lead_time_std_days`), `Supplier.lead_time_days`, `PurchaseOrder` (délais mesurés) | `analytics/recommendations/{id}/`, `suppliers/{id}/lead-time-stats/` | `/reapprovisionnement` (panneau : valeurs utilisées) | `apps/analytics/tests/test_replenishment.py::test_z_follows_the_service_level`, `::test_safety_stock_combines_demand_and_lead_time_variability`, `::test_without_lead_time_variability_the_safety_stock_is_z_sigma_root_l`, `::test_reorder_point_is_lead_time_demand_plus_safety_stock`, `::test_the_abc_class_sets_the_service_level` ; `apps/analytics/tests/test_recommendations.py::test_the_lead_time_comes_from_the_received_orders` ; `apps/analytics/tests/test_recommendations_api.py::test_the_stock_chart_shows_the_latest_reorder_point` |
| F-6.2-2 | Estimer la quantité optimale à commander | `Recommendation` (`eoq`, `suggested_qty`) | idem | idem | `apps/analytics/tests/test_replenishment.py::test_eoq`, `::test_a_position_under_the_reorder_point_orders_today`, `::test_the_gap_to_the_reorder_point_wins_over_a_smaller_eoq` |
| F-6.2-3 | Prendre en compte le stock disponible et les commandes en attente | `Recommendation` (`on_hand`, `pending_qty`, `inventory_position`), `PurchaseOrderLine` (reste à recevoir des commandes `PENDING` et `PARTIALLY_RECEIVED`) | idem | colonne « Stock / position » | `apps/analytics/tests/test_recommendations.py::test_the_position_counts_what_remains_to_receive` ; `apps/analytics/tests/test_replenishment.py::test_a_position_above_the_reorder_point_orders_when_it_reaches_it` |
| F-6.2-4 | Identifier les produits à réapprovisionner en priorité | `Recommendation.priority`, `days_of_cover` | `analytics/recommendations/?ordering=priority`, `…/summary/` | `/reapprovisionnement` (badge de priorité, barre de couverture) | `apps/analytics/tests/test_replenishment.py::test_priority_from_days_of_cover`, `::test_ties_are_broken_by_abc_class`, `::test_the_budget_goes_to_the_most_urgent_orders_first`, `::test_an_order_out_of_budget_says_why` ; `apps/analytics/tests/test_recommendations.py::test_a_budget_keeps_the_most_urgent_orders` ; `apps/analytics/tests/test_recommendations_api.py::test_the_list_shows_open_recommendations_by_priority` ; `e2e/replenishment.spec.ts` › après une analyse, les recommandations sont triées par priorité… |
| F-6.2-5 | Proposer une date indicative de réapprovisionnement | `Recommendation.suggested_date` | idem | colonne « Date suggérée » | `apps/analytics/tests/test_replenishment.py::test_a_position_above_the_reorder_point_orders_when_it_reaches_it`, `::test_a_position_under_the_reorder_point_orders_today` |
| F-6.2-6 | Afficher des recommandations dans le tableau de bord | `Recommendation` | `dashboard/summary/` (`to_process.recommendations`) | « À traiter → Commandes à passer » | `apps/analytics/tests/test_recommendations_api.py::test_the_dashboard_lists_the_high_priority_orders` ; `src/features/dashboard/dashboard-view.test.tsx` |
| F-6.2-A | Agir sur les recommandations : créer les commandes (une par fournisseur, une ligne par recommandation), ignorer (UC-25, UC-26) | `Recommendation` (`status`, `decided_by`), `PurchaseOrder`, `PurchaseOrderLine.recommendation` | `POST analytics/recommendations/create-orders/`, `…/{id}/dismiss/` | `/reapprovisionnement` (sélection, « Créer les commandes »), fiche produit, `/alertes` | `apps/analytics/tests/test_recommendations.py::test_create_orders_makes_one_order_per_supplier`, `::test_create_orders_is_all_or_nothing`, `::test_a_recommendation_of_an_older_run_cannot_be_ordered`, `::test_an_archived_product_creates_nothing`, `::test_dismiss_keeps_the_reason_and_is_audited` ; `apps/analytics/tests/test_recommendations_api.py::test_both_roles_create_orders`, `::test_both_roles_dismiss`, `::test_a_handled_recommendation_is_409_and_creates_nothing`, `::test_dismiss_needs_a_reason_and_an_open_recommendation` ; `src/features/replenishment/replenishment.test.tsx` › reviews the selection by supplier and creates one order per supplier, › asks for a reason before dismissing ; `e2e/replenishment.spec.ts` (3 recommandations de 2 fournisseurs → 2 commandes ; ignorer ; le gestionnaire crée une commande) |
| F-6.2-R | Résultat : quand commander et quelle quantité, moins de ruptures et de surstock | `Recommendation` (`rationale`, `simulation`) | `…/{id}/` | panneau latéral (justification, graphique de simulation) | `apps/analytics/tests/test_replenishment.py::test_simulation_counts_stock_outs_fill_rate_and_costs`, `::test_simulation_receives_orders_after_the_lead_time`, `::test_a_rolling_policy_follows_the_demand_known_each_monday`, `::test_compare_and_aggregate` ; `src/features/replenishment/replenishment.test.tsx` › opens the side sheet with the rationale, the values and the simulation |

### 3.3 Détection avancée des anomalies (§6.3)

| ID | Exigence | Entité(s) | Endpoint(s) | Page(s) | Test(s) |
|---|---|---|---|---|---|
| F-6.3-1 | Détecter les sorties de quantités anormalement élevées | `Anomaly` (`LARGE_OUT`) | `analytics/anomalies/?kind=LARGE_OUT` | `/anomalies` | `apps/analytics/tests/test_anomalies_rules.py::test_large_out_robust_zscore_flags_obvious_outlier`, `::test_normal_outs_not_flagged` |
| F-6.3-2 | Identifier les mouvements répétitifs inhabituels | `Anomaly` (`BURST`, `related_movements`) | idem | idem | `apps/analytics/tests/test_anomalies_rules.py::test_burst_5_movements_same_user_60_minutes` |
| F-6.3-3 | Détecter les variations importantes et inattendues du stock | `Anomaly` (`SUDDEN_VARIATION`, `LOSS_SPIKE`) | idem | idem | `apps/analytics/tests/test_anomalies_rules.py::test_sudden_daily_variation`, `::test_loss_spike` |
| F-6.3-4 | Identifier les incohérences entre quantités enregistrées et disponibles | `Anomaly` (`STOCK_INCONSISTENCY`, `LARGE_ADJUSTMENT`, `FREQUENT_ADJUSTMENTS`) | idem | idem | `apps/analytics/tests/test_anomalies_rules.py::test_stock_recomputed_differs_from_quantity`, `::test_large_and_frequent_adjustments`, `::test_off_hours_uses_working_days_and_hours_in_nouakchott_time` |
| F-6.3-5 | Attribuer un niveau de risque | `Anomaly` (`score`, `risk_level`, `contributing_factors`) | `analytics/anomalies/?risk_level=` | badge de risque + barre de score | `apps/analytics/tests/test_anomalies_ensemble.py::test_score_normalized_and_risk_thresholds_from_settings` ; `apps/analytics/tests/test_anomalies_ml.py::test_isolation_forest_and_lof_scores_in_0_1` |
| F-6.3-6 | Générer des alertes et conserver leur historique | `Anomaly` (`fingerprint`, toutes exécutions conservées) | `notifications/summary/`, `dashboard/summary/` (`high_risk_anomalies`), `analytics/anomalies/` | cloche, « À traiter », `/anomalies` (onglets par statut) | `apps/analytics/tests/test_anomalies_ensemble.py::test_same_anomaly_not_flagged_twice`, `::test_reviewed_movements_excluded_from_training` ; `apps/core/tests/test_notifications_api.py::test_summary_counts_open_alerts_and_high_risk_anomalies` |
| F-6.3-7 | Présenter les détails des opérations pour vérification (UC-28) | `Anomaly`, `StockMovement`, `AuditLog` (`ANOMALY_REVIEW`) | `…/{id}/` (`AnomalyDetail`), `…/{id}/review/` | `/anomalies/[id]` (phrase, facteurs, mouvement, graphique, formulaire) | `apps/analytics/tests/test_api_anomalies.py::test_detail_includes_movement_and_related`, `::test_review_requires_comment_for_justified`, `::test_review_audit_logged` ; `e2e/anomalies.spec.ts › vérifier une anomalie` |
| F-6.3-8 | Méthodes statistiques et Machine Learning adaptées | `RuleDetector`, `IsolationForestDetector`, `LocalOutlierFactorDetector`, `AnomalyEnsemble` | — | — | `apps/analytics/tests/test_evaluate_models.py::test_anomaly_precision_recall_f1_rules_vs_ml_vs_ensemble` (anomalies injectées) |
| F-6.3-R | Résultat : identifier rapidement et aider à vérifier | `Anomaly.explanation` (français) | `analytics/anomalies/` | `/anomalies` | `apps/analytics/tests/test_anomalies_ensemble.py::test_every_anomaly_has_french_explanation` |

### 3.4 Classification ABC/XYZ (§6.4)

| ID | Exigence | Entité(s) | Endpoint(s) | Page(s) | Test(s) |
|---|---|---|---|---|---|
| F-6.4-1 | Classes A / B / C selon la part de la valeur | `ProductClassification` (`abc_class`, `cumulative_share`), `SystemSettings` (80 % / 95 %) | `analytics/classifications/?abc_class=` | `/classification` | `apps/analytics/tests/test_abc_xyz.py::test_abc_on_five_products`, `::test_abc_thresholds_are_configurable`, `::test_abc_first_product_is_a_even_above_the_threshold`, `::test_abc_without_value_is_c_and_ties_are_stable` |
| F-6.4-2 | Classes X / Y / Z selon la régularité de la demande | `ProductClassification` (`xyz_class`, `cv`), `SystemSettings` (CV 0,5 / 1,0) | `?xyz_class=` | idem | `apps/analytics/tests/test_abc_xyz.py::test_xyz_thresholds`, `::test_product_without_demand_is_z_and_flagged`, `::test_months_before_creation_are_ignored` |
| F-6.4-3 | Calculer la valeur de consommation | `ProductClassification.consumption_value`, `value_share` | `…/pareto/` | graphique de Pareto | `apps/analytics/tests/test_abc_xyz.py::test_abc_on_five_products`, `::test_demand_outside_the_period_is_ignored` ; `apps/analytics/tests/test_api.py::test_pareto_points` |
| F-6.4-4 | Analyser la variabilité de la demande | `ProductClassification` (`cv`, `adi`, `cv2`, `demand_profile`) | `analytics/classifications/` | tableau (CV, profil) | `apps/analytics/tests/test_abc_xyz.py::test_demand_profiles`, `::test_adi_cutoff_is_strict`, `::test_weekly_buckets_start_with_the_period` |
| F-6.4-5 | Classer automatiquement les produits | `ProductClassification`, `AnalyticsRun` (`ABC_XYZ`) | `POST analytics/runs/ {module ABC_XYZ}`, nuit (UC-36) | `/analyses` | `apps/analytics/tests/test_runs.py::test_triggered_run_goes_queued_running_success`, `::test_step_run_twice_does_not_duplicate_results`, `::test_second_trigger_while_active_is_refused`, `::test_nightly_run_follows_the_settings_switch` ; `apps/analytics/tests/test_api.py::test_admin_triggers_a_run_and_gets_202`, `::test_manager_cannot_trigger` ; `src/features/analytics/analyses-view.test.tsx` ; `e2e/analytics.spec.ts › lance la classification, la suit jusqu'à « Terminée » et filtre la matrice`, `› gestionnaire › voit l'historique et la classification, sans pouvoir lancer` |
| F-6.4-6 | Afficher les résultats dans un tableau ou une matrice | `ProductClassification` | `…/matrix/` (9 cellules), `analytics/classifications/` | `/classification` (matrice 3×3 cliquable, tableau) | `apps/analytics/tests/test_api.py::test_matrix_has_nine_cells`, `::test_classification_filters` ; `src/features/analytics/classification-view.test.tsx` ; `e2e/analytics.spec.ts › lance la classification, la suit jusqu'à « Terminée » et filtre la matrice` |
| F-6.4-7 | Identifier les produits nécessitant une surveillance particulière | `ProductClassification.needs_attention()` (`AY`, `AZ`, `BZ`), `Alert` (`CLASS_CHANGE`, UC-38) | `?needs_attention=true`, `?changed=true`, `alerts/?type=CLASS_CHANGE` | `/classification` (cellules signalées, changements), `/alertes` | `apps/analytics/tests/test_api.py::test_needs_attention_and_changed` ; `apps/analytics/tests/test_runs.py::test_transitions_compare_with_the_previous_run`, `::test_class_change_alert_is_refreshed_not_duplicated` ; `apps/analytics/tests/test_classes_elsewhere.py::test_dashboard_lists_products_to_watch` ; `src/features/dashboard/dashboard-view.test.tsx` (produits à surveiller) |
| F-6.4-8 | Adapter les recommandations de gestion selon la classification | `SystemSettings.service_level_{a,b,c}`, `Recommendation.service_level`, conseils par cellule | `…/matrix/` (`advice`), `products/{id}/insights/` | panneau de conseils, fiche produit | `apps/analytics/tests/test_api.py::test_matrix_has_nine_cells` (conseil par cellule), `::test_classifications_default_to_the_latest_run` ; niveau de service par classe : `apps/analytics/tests/test_replenishment.py::test_the_abc_class_sets_the_service_level` |
| F-6.4-R | Résultat : identifier les produits importants et adapter la stratégie | `ProductClassification` (historique par exécution) | `?product=&all_runs=true` | onglet de la fiche produit (historique des classes) | `apps/analytics/tests/test_api.py::test_class_history_of_a_product` ; `apps/analytics/tests/test_classes_elsewhere.py::test_products_carry_their_current_class` ; `src/features/catalog/products-view.test.tsx` (colonne et filtre Classe) |

---

## 4. Besoins non fonctionnels (§7)

| ID | Exigence | Mise en œuvre | Endpoint(s) / page(s) | Test(s) |
|---|---|---|---|---|
| NF-1 | **Sécurité** : protection des comptes et des données | JWT 15 min / 7 j avec rotation et liste noire, cookies `httpOnly` via BFF, limitation de connexion, validateurs de mot de passe, permissions sur chaque endpoint, secrets dans `.env`, `prod.py` durci (HSTS, cookies sécurisés), contrôle d'origine sur les écritures BFF | tous | [RÔLES] ; `apps/accounts/tests/test_auth_api.py::test_login_throttled_after_5_attempts_429` ; `apps/core/tests/test_settings_prod.py::test_prod_security_flags` ; `src/app/api/backend/proxy.test.ts` (origine refusée, jeton jamais renvoyé au client) ; `e2e/auth.spec.ts › aucun jeton dans localStorage ni dans les cookies lisibles` ; revue de sécurité avant chaque mise en production de phase |
| NF-2 | **Performance** : affichage rapide des informations et des analyses | Index composites et trigrammes, pagination, annotations SQL, pas de N+1, Celery pour les calculs, rendu serveur du tableau de bord | listes, `dashboard/summary/` | tests `*_query_count` (`django_assert_num_queries`) sur chaque liste ; `apps/dashboard/tests/test_performance.py::test_summary_under_300ms_with_demo_volume` ; `e2e/dashboard.spec.ts › premières données affichées en moins d'une seconde` ; vérification de performance de la phase 8 |
| NF-3 | **Fiabilité** : cohérence des quantités après chaque opération | `record_movement` atomique avec verrou, `CHECK quantity >= 0`, trigger d'immuabilité, contrôle de cohérence | `movements/`, `purchase-orders/{id}/receive/` | `apps/inventory/tests/test_record_movement.py::test_quantity_equals_sum_of_movements`, `::test_concurrent_outs_never_go_negative` ; `apps/core/tests/test_seed_demo_data.py::test_stock_is_never_negative_and_equals_the_sum_of_movements`, `::test_every_reception_has_its_movements`, `::test_the_check_reports_each_kind_of_inconsistency` ; `GET health/` → `apps/core/tests/test_health.py` |
| NF-4 | **Ergonomie** : interface simple, claire et facile à utiliser | Système de design de `frontend/CLAUDE.md`, français partout, états chargement / vide / erreur, toasts, confirmations, infobulles des termes techniques, accessibilité (labels, clavier, contraste AA) | toutes les pages | page `/design` validée avant les pages métier ; captures 1440 / 390 px clair / sombre dans `docs/screenshots/` ; `e2e/visual.spec.ts` (`toHaveScreenshot`) ; `e2e/a11y.spec.ts` (`@axe-core/playwright`, aucune violation WCAG 2.1 AA sur chaque page principale, clair et sombre) ; tests Testing Library par rôle ARIA |
| NF-5 | **Maintenabilité** : code organisé et facile à modifier | Apps par domaine, vues minces, services, fonctions d'analyse pures, types générés depuis OpenAPI, ruff, pyright, ESLint, Prettier, pre-commit | — | CI GitHub Actions : `ruff check`, `ruff format --check`, `pyright`, `pytest --cov` (≥ 85 % sur `inventory` et `analytics`), `npm run lint`, `typecheck`, `test`, `build` |
| NF-6 | **Compatibilité** : navigateurs web modernes | Next.js (cibles navigateurs par défaut), mise en page responsive 390–1440 px | toutes | Suite E2E complète sur Chromium ; suite courte `e2e/smoke.spec.ts` (connexion, tableau de bord, enregistrement d'un mouvement, téléchargement d'un rapport) sur Firefox et WebKit ; captures à 390 px — décision D3 (§ 8) |
| NF-7 | **Précision** : prévisions évaluées sur les données disponibles | Backtest à origine glissante, WAPE / MAE / RMSE / biais, comparaison à la référence naïve, précision réalisée (prévision vs réel), rapport d'évaluation | `analytics/forecasts/overview/`, `…/by-product/{id}/` (`metrics`, `candidates`, `realized_accuracy`) | `apps/analytics/tests/test_forecasting.py::test_metrics_mae_rmse_and_bias`, `::test_wape_handles_weeks_without_demand`, `::test_selection_uses_mae_when_every_actual_week_is_zero`, `::test_the_global_model_is_scored_on_the_same_origins` ; `apps/analytics/tests/test_forecasts_api.py::test_summary_compares_with_the_naive_baseline` ; `apps/analytics/tests/test_evaluate_models.py::test_report_written_with_metrics_per_profile` (Phase 8) |
| NF-8 | **Traçabilité** : historique des opérations et des décisions importantes | `AuditLog` immuable (trigger), `StockMovement` immuable, `AnalyticsRun` pour chaque résultat, décisions horodatées (`decided_by`, `reviewed_by`, `resolved_by`) | `audit-logs/`, `analytics/runs/` ; `/journal`, `/analyses` | `apps/core/tests/test_audit.py::test_every_write_service_logs_in_same_transaction` (paramétré sur chaque service), `::test_auditlog_immutable_trigger` ; `apps/core/tests/test_audit_api.py::test_only_admins_read_the_journal`, `::test_filters`, `::test_filter_by_author_and_object`, `::test_detail_shows_the_changes_in_french` ; `apps/core/tests/test_audit_display.py` ; `src/features/audit/audit-view.test.tsx` ; `e2e/journal.spec.ts › le journal montre une modification avec ses valeurs avant / après`, `› le gestionnaire est renvoyé du journal, et l'API le refuse (403)` |

---

## 5. Modélisation des données (§9)

| Entité du cahier | Modèle | Table | Diagrammes |
|---|---|---|---|
| Utilisateur | `User` | `accounts_user` | classes vue 1, ERD § 2.1 |
| Produit | `Product` | `catalog_product` | ERD § 2.4 |
| Catégorie | `Category` | `catalog_category` | ERD § 2.2 |
| Fournisseur | `Supplier` | `catalog_supplier` | ERD § 2.3 |
| Mouvement de stock | `StockMovement` | `inventory_stockmovement` | ERD § 2.5 |
| Alerte | `Alert` | `inventory_alert` | ERD § 2.7 |
| Anomalie | `Anomaly` | `analytics_anomaly` | ERD § 2.11 |
| Prévision | `Forecast` | `analytics_forecast` | ERD § 2.9 |
| Recommandation | `Recommendation` | `analytics_recommendation` | ERD § 2.10 |
| Classification produit | `ProductClassification` | `analytics_productclassification` | ERD § 2.12 |
| Ajouts justifiés | `PurchaseOrder` et `PurchaseOrderLine` (§6.2), `AnalyticsRun` (§7), `AuditLog` (§7), `SystemSettings` (§4) | `inventory_purchaseorder`, `inventory_purchaseorderline`, `analytics_analyticsrun`, `core_auditlog`, `core_systemsettings` | ERD § 2.6, 2.6.1, 2.8, 2.13, 2.14 ; architecture D8–D10 |

Test commun : `apps/core/tests/test_migrations.py::test_no_missing_migrations` (`makemigrations --check`) et `::test_constraints_exist_in_database` (contraintes et triggers de l'ERD § 3 présents après migration).

---

## 6. Contraintes du projet (§10)

| ID | Contrainte | Réponse | Vérification |
|---|---|---|---|
| C-1 | Développement principalement en Python | Toute la logique métier, les autorisations, les analyses et les rapports sont en Python (Django, pandas, NumPy, scikit-learn, Matplotlib) ; le frontend ne fait qu'afficher | Revue d'architecture ; frontend sans calcul métier (revue de code de chaque page) |
| C-2 | Fonctionner dans un environnement web | Application web Next.js + API REST, `docker compose up --build` | `e2e/*` ; README vérifié en phase 9 |
| C-3 | Opérations de stock enregistrées et vérifiables | Mouvements immuables avec responsable, date et stock après opération ; journal d'audit ; détecteur `STOCK_INCONSISTENCY` | F-5.5-S4, F-5.5-S5, NF-8 |
| C-4 | Accès uniquement aux fonctionnalités autorisées selon le rôle | Permissions DRF sur chaque endpoint, interface adaptée au rôle | [RÔLES] ; F-5.1-5 |
| C-5 | Fonctionnalités intelligentes basées sur les données historiques disponibles | Toutes les analyses lisent les mouvements et commandes réels via `data.py` ; pas de donnée fictive dans l'interface | `apps/analytics/tests/test_data.py` ; données de démonstration = historique de 18 mois (`seed_demo_data`) |
| C-6 | Prévisions présentées comme des estimations | Intervalle à 80 %, mention « Estimation » et `disclaimer`, « confiance faible » pour les historiques courts | F-6.1-R ; `src/features/forecasts/forecasts.test.tsx` (mention « Estimation », confiance faible) ; `e2e/analytics.spec.ts` (« Confiance faible », « Estimation ») |
| C-7 | Performances des modèles évaluées avec des mesures adaptées | WAPE, MAE, RMSE, biais (pas de MAPE) ; précision / rappel / F1 / courbe PR pour les anomalies | NF-7 ; F-6.3-8 ; `docs/evaluation/report.md` |
| C-8 | Données d'analyse suffisamment cohérentes et pertinentes | Demande = `SALE` + `INTERNAL_USE` uniquement ; semaines manquantes = 0 ; contrôle de cohérence du stock ; mouvements vérifiés comme `JUSTIFIED` / `FALSE_POSITIVE` exclus de l'entraînement ; données de démonstration réalistes | `apps/analytics/tests/test_data.py::test_weekly_demand_excludes_loss_and_returns_and_fills_missing_weeks_with_zero` ; `apps/core/tests/test_seed_demo_data.py::test_seed_is_reproducible_and_reset_replaces_everything`, `::test_stock_is_never_negative_and_equals_the_sum_of_movements`, `::test_the_anomaly_file_matches_existing_movements` |
| C-9 | Respecter les délais du cours | Feuille de route en 9 phases du `CLAUDE.md` racine, une fonctionnalité à la fois, commits par étape | Suivi des phases cochées dans `CLAUDE.md` |

---

## 7. Livrables attendus (§11)

| # | Livrable | Emplacement | Phase | Vérification |
|--:|---|---|:-:|---|
| 1 | Cahier des charges | `docs/cahier-des-charges.md` | 1 | Fait |
| 2 | Diagrammes UML (cas d'utilisation, classes, séquences) | `docs/uml/use-cases.md`, `class-diagram.md`, `sequences.md` + `docs/uml/img/*.svg` | 2 | Rendu SVG sans erreur par mermaid-cli |
| 3 | Modèle de base de données | `docs/database/erd.md` + `img/*.svg` | 2 | Rendu SVG ; `test_constraints_exist_in_database` en phase 5 |
| 4 | Code source complet | `backend/`, `frontend/`, dépôt GitHub | 3–8 | CI verte |
| 5 | Interface web fonctionnelle | `frontend/` (pages de `frontend/CLAUDE.md`) | 4–7 | `e2e/*`, captures `docs/screenshots/` |
| 6 | Module de prédiction de la demande | `backend/apps/analytics/services/forecasting/`, `/previsions` | 7 | §3.1 ci-dessus |
| 7 | Module d'optimisation du réapprovisionnement | `replenishment.py`, `simulation.py`, `/reapprovisionnement` | 7 | §3.2 |
| 8 | Module de détection des anomalies | `anomalies/`, `/anomalies` | 7 | §3.3 |
| 9 | Module de classification ABC/XYZ | `abc_xyz.py`, `/classification` | 7 | §3.4 |
| 10 | Tableau de bord statistique et intelligent | `apps/dashboard/`, `/tableau-de-bord` | 6 | §2.7 |
| 11 | Rapport de tests et d'évaluation des fonctionnalités intelligentes | `docs/evaluation/report.md`, graphiques PNG, `docs/evaluation/injected_anomalies.csv`, rapports de couverture CI | 8 | `evaluate_models` ; `test_evaluate_models.py` |
| 12 | Documentation technique et guide utilisateur | `docs/technical/` (architecture, déploiement, décisions), `docs/api/` (`endpoints.md`, `openapi.yaml`), `docs/guide-utilisateur.md` (français, captures) | 2, 9 | Relecture ; captures à jour |
| 13 | Présentation et démonstration | `docs/demo-script.md`, comptes de démonstration de `seed_demo_data` | 9 | Répétition du scénario sur `docker compose up --build` |

---

## 8. Décisions (anciennes questions ouvertes)

Points non tranchés par le cahier, décidés le 2026-12-22 et inscrits au « Decisions log »
du `CLAUDE.md` racine. Aucune question ne reste ouverte.

| # | Question | Décision |
|--:|---|---|
| D1 | Le Gestionnaire peut-il saisir des ajustements ? | Oui, avec commentaire obligatoire ; journalisés et surveillés par `LARGE_ADJUSTMENT` / `FREQUENT_ADJUSTMENTS`. |
| D2 | Antériorité maximale d'un mouvement (`occurred_at`) ? | 7 jours dans le passé au maximum, pas dans le futur (tolérance 5 min). |
| D3 | Navigateurs testés (§7 Compatibilité) ? | Suite E2E complète sur Chromium ; suite courte (connexion, tableau de bord, enregistrement d'un mouvement, téléchargement d'un rapport) sur Firefox et WebKit. |
| D4 | Audit d'accessibilité automatique ? | Oui : `@axe-core/playwright` ajouté ; contrôle sur chaque page principale. |
| D5 | Commande à une ou plusieurs lignes ? | **Plusieurs lignes** : `PurchaseOrder` (un fournisseur, statut `PENDING` / `PARTIALLY_RECEIVED` / `RECEIVED` / `CANCELLED` dérivé des lignes) + `PurchaseOrderLine` (produit, quantité, quantité reçue, coût unitaire, recommandation facultative). Tous les produits d'une commande ont pour fournisseur principal celui de la commande. Réception avec une quantité par ligne. « Créer les commandes » depuis une sélection de recommandations : une commande par fournisseur, une ligne par recommandation. Délai fournisseur toujours mesuré de `ordered_at` à `received_at`. |
| D6 | Plusieurs fournisseurs par produit ? | Non : un fournisseur principal par produit (une entrée libre peut venir d'un autre fournisseur). |
| D7 | Canal des alertes ? | Dans l'application uniquement, pas d'email ni de SMS. |
| D8 | Mot de passe oublié ? | Réinitialisé par l'administrateur (`users/{id}/set-password/`) ; la page de connexion indique « Mot de passe oublié ? Contactez votre administrateur. » |
| D9 | Contenu du rapport « performances des produits » ? | Demande (quantité, valeur), rotation, couverture en jours, jours de rupture, classes ABC/XYZ, précision de prévision, par produit, sur une période (90 jours par défaut). |
| D10 | Fuseau, jours et heures ouvrés ? | Fuseau `Africa/Nouakchott` ; jours et heures ouvrés dans `SystemSettings` (`working_days`, défaut lundi–vendredi ; `working_hours_start` / `working_hours_end`, défaut 08:00–18:00), utilisés par le détecteur `OFF_HOURS`. |
| D11 | Supprimer une catégorie contenant des produits actifs ? | Refusé (409) avec un message donnant le nombre de produits concernés. |
| D12 | Fréquence des analyses ? | Chaque nuit à 02:00 + lancement manuel par l'administrateur. |
