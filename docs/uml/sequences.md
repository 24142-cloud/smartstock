# Diagrammes de séquence — SmartStock

> Livrable n° 2 du cahier des charges (§11) — diagrammes UML de séquence.
> Les participants reprennent les composants de `docs/technical/architecture.md`, les
> services et exceptions de `docs/uml/class-diagram.md` et les endpoints de
> `docs/api/endpoints.md` (chemins Django relatifs à `/api/v1/`).

| # | Scénario | Cas d'utilisation | Rendu |
|--:|---|---|---|
| 1 | Connexion, appel authentifié et rafraîchissement sur 401 | UC-01, UC-02 | [`img/seq-login.svg`](img/seq-login.svg) |
| 2 | Sortie de stock (verrou, stock insuffisant, alerte, audit) | UC-14, UC-35 | [`img/seq-stock-exit.svg`](img/seq-stock-exit.svg) |
| 3 | Réception d'une commande fournisseur, quantité par ligne (partielle ou complète) | UC-18 | [`img/seq-receive-po.svg`](img/seq-receive-po.svg) |
| 4 | Exécution d'une analyse (déclenchement, chaîne Celery, résultats, suivi) | UC-31, UC-36 | [`img/seq-analytics-run.svg`](img/seq-analytics-run.svg) |
| 5 | Vérification d'une anomalie | UC-27, UC-28 | [`img/seq-anomaly-review.svg`](img/seq-anomaly-review.svg) |
| 6 | Création des commandes depuis des recommandations (une par fournisseur) | UC-25 | [`img/seq-order-from-recommendation.svg`](img/seq-order-from-recommendation.svg) |

Participants communs :

- **Navigateur** : application Next.js côté client (React, TanStack Query).
- **BFF Next.js** : route handlers `src/app/api/auth/*` et proxy `src/app/api/backend/[...path]` ; seul composant qui manipule les jetons.
- **API Django** : vues DRF (minces) → services (`services.py`) → ORM.
- **PostgreSQL**, **Redis** (broker Celery), **Worker Celery**, **Celery beat**.

---

## 1. Connexion, appel authentifié et rafraîchissement

Les jetons JWT ne quittent jamais le serveur Next.js : le navigateur ne reçoit que des
cookies `httpOnly` (`ss_access` 15 min, `ss_refresh` 7 jours), illisibles en JavaScript.

<!-- diagram: seq-login -->
```mermaid
sequenceDiagram
    autonumber
    actor U as Utilisateur
    participant B as Navigateur
    participant N as BFF Next.js
    participant D as API Django
    participant DB as PostgreSQL

    U->>B: Saisit email et mot de passe sur /connexion
    B->>N: POST /api/auth/login {email, password}
    N->>D: POST auth/login/ {email, password}
    D->>D: Limitation 5 tentatives / minute / IP
    alt Trop de tentatives
        D-->>N: 429 throttled
        N-->>B: 429 « Trop de tentatives, réessayez dans 60 s. »
    else Identifiants invalides ou compte désactivé
        D->>DB: INSERT AuditLog (LOGIN_FAILED, sans mot de passe)
        D-->>N: 401 authentication_failed
        N-->>B: 401
        B-->>U: « Email ou mot de passe incorrect »
    else Identifiants valides
        D->>DB: SELECT User WHERE lower(email) = ...
        D->>DB: UPDATE last_login, INSERT OutstandingToken, INSERT AuditLog (LOGIN)
        D-->>N: 200 {access, refresh, user}
        N->>N: Set-Cookie ss_access et ss_refresh (httpOnly, Secure, SameSite=Lax)
        N-->>B: 200 {user} (aucun jeton dans le corps)
        B->>B: Redirection vers ?next= ou /tableau-de-bord
    end

    Note over B,D: Appel authentifié ordinaire
    B->>N: GET /api/backend/products/?page=1 (cookies envoyés automatiquement)
    N->>D: GET products/?page=1 + Authorization: Bearer access
    D-->>N: 200 {count, next, previous, results}
    N-->>B: 200 (réponse relayée)

    Note over B,D: Jeton d'accès expiré après 15 min
    B->>N: GET /api/backend/alerts/
    N->>D: GET alerts/ + Bearer access expiré
    D-->>N: 401 authentication_failed
    N->>D: POST auth/refresh/ {refresh}
    alt Refresh valide
        D->>DB: Blacklist ancien refresh, INSERT nouveau OutstandingToken (rotation)
        D-->>N: 200 {access, refresh}
        N->>D: GET alerts/ + Bearer nouvel access (rejouée une seule fois)
        D-->>N: 200
        N-->>B: 200 + Set-Cookie nouveaux jetons
    else Refresh expiré ou révoqué
        D-->>N: 401
        N-->>B: 401 + cookies effacés
        B->>B: Redirection vers /connexion?next=/alertes
    end

    Note over U,DB: Déconnexion
    U->>B: Menu utilisateur, « Se déconnecter »
    B->>N: POST /api/auth/logout
    N->>D: POST auth/logout/ {refresh}
    D->>DB: INSERT BlacklistedToken, INSERT AuditLog (LOGOUT)
    D-->>N: 204
    N-->>B: 204 + cookies effacés
    B->>B: Redirection vers /connexion
```

Remarques :
- `src/proxy.ts` (Next.js 16) redirige vers `/connexion?next=…` toute page protégée demandée sans cookie de session ; la vérification réelle reste celle de l'API.
- Le rafraîchissement est fait **une seule fois** par requête ; des requêtes concurrentes partagent la même promesse de rafraîchissement côté BFF pour ne pas consommer deux fois le même refresh (rotation).

---

## 2. Sortie de stock

Service `inventory.services.record_movement` — seul chemin qui modifie `Product.quantity`.

<!-- diagram: seq-stock-exit -->
```mermaid
sequenceDiagram
    autonumber
    actor G as Gestionnaire
    participant B as Navigateur
    participant N as BFF Next.js
    participant V as MovementViewSet
    participant S as record_movement
    participant AS as AlertService
    participant AU as AuditService
    participant DB as PostgreSQL

    G->>B: Panneau « Sortie », produit, quantité 50, motif Vente
    B->>B: Validation Zod, affiche « Disponible : 42 » et bloque 50 > 42
    Note right of B: Le contrôle client est une aide. L'API vérifie toujours.
    B->>N: POST /api/backend/movements/ {product, movement_type OUT, quantity, reason, occurred_at}
    N->>V: POST movements/ + Bearer
    V->>V: IsAuthenticatedStaff, MovementCreateSerializer.is_valid()
    alt Données invalides (motif manquant, quantité < 1, date future)
        V-->>N: 400 validation_error {errors par champ}
        N-->>B: 400
        B-->>G: Messages sous les champs concernés
    else Données valides
        V->>S: record_movement(product_id, OUT, quantity, user, reason, occurred_at)
        S->>DB: BEGIN (transaction.atomic)
        S->>DB: SELECT ... FROM catalog_product WHERE id = ... FOR UPDATE
        Note over S,DB: Le verrou de ligne sérialise les mouvements concurrents du même produit
        alt Produit archivé
            S->>DB: ROLLBACK
            S-->>V: ArchivedObjectError
            V-->>N: 409 conflict « Ce produit est archivé. »
            N-->>B: 409
        else quantity > stock disponible
            S->>DB: ROLLBACK
            S-->>V: InsufficientStockError(available=42, requested=50)
            V-->>N: 409 conflict « Stock insuffisant : 42 unités disponibles, 50 demandées. »
            N-->>B: 409
            B-->>G: Erreur sur le champ quantité, rien n'est enregistré
        else Stock suffisant
            S->>DB: UPDATE catalog_product SET quantity = quantity - n
            S->>DB: INSERT inventory_stockmovement (quantity_after, created_by, occurred_at)
            S->>AS: evaluate_stock_alerts(product)
            alt quantity == 0
                AS->>DB: Résout LOW_STOCK ouverte, INSERT Alert OUT_OF_STOCK
            else 0 < quantity <= min_threshold
                AS->>DB: INSERT Alert LOW_STOCK si aucune ouverte (index unique partiel)
            else quantity > min_threshold
                AS->>DB: UPDATE Alert SET resolved_at = now() pour les alertes ouvertes
            end
            S->>AU: log(user, STOCK_MOVEMENT, movement, changes, ip)
            AU->>DB: INSERT core_auditlog
            S->>DB: COMMIT
            S-->>V: StockMovement
            V-->>N: 201 Movement
            N-->>B: 201
            B->>B: Invalide produit, mouvements, alertes, tableau de bord, notifications
            B-->>G: Toast « Sortie enregistrée : 8 unités. Stock restant 34. »
        end
    end
```

Garanties : tout ou rien (`atomic`) ; `CHECK (quantity >= 0)` en base en dernier rempart ;
le trigger `stockmovement_immutable` interdit toute modification ultérieure du mouvement.

---

## 3. Réception d'une commande fournisseur

Service `receive_purchase_order` : une quantité par ligne (réception partielle autorisée) ;
chaque ligne reçue passe par `record_movement` (même verrou, mêmes alertes) ; le statut de
la commande est **dérivé des lignes** dans la **même transaction**. Exemple : commande
`CMD-2026-0311` à deux lignes (riz 200, huile 60), réception de 120 riz seulement.

<!-- diagram: seq-receive-po -->
```mermaid
sequenceDiagram
    autonumber
    actor G as Gestionnaire
    participant B as Navigateur
    participant N as BFF Next.js
    participant V as PurchaseOrderViewSet
    participant S as receive_purchase_order
    participant RM as record_movement
    participant DB as PostgreSQL

    G->>B: /commandes/311, « Réceptionner », saisit 120 sur la ligne riz, 0 sur la ligne huile
    B->>N: POST /api/backend/purchase-orders/311/receive/ {received_at, lines: [{line 902, quantity 120}]}
    N->>V: POST purchase-orders/311/receive/
    V->>V: ReceiveSerializer (au moins une quantité > 0, date non future)
    V->>S: receive_purchase_order(311, {902: 120}, received_at, user)
    S->>DB: BEGIN, SELECT purchase_order FOR UPDATE, SELECT lignes FOR UPDATE
    alt Commande RECEIVED ou CANCELLED
        S->>DB: ROLLBACK
        S-->>V: InvalidStateError
        V-->>N: 409 « Cette commande est déjà réceptionnée ou annulée. »
    else Ligne d'une autre commande, ou quantité > reste de la ligne
        S->>DB: ROLLBACK
        S-->>V: ValidationError
        V-->>N: 400 {errors: {lines: {"0": {quantity: ["Reste à recevoir : 200 unités."]}}}}
    else Réception valide
        loop Pour chaque ligne avec une quantité > 0
            S->>RM: record_movement(product, IN, 120, user, supplier, purchase_order_line 902, occurred_at = received_at)
            RM->>DB: SELECT product FOR UPDATE, UPDATE quantity, INSERT movement IN
            RM->>DB: Réévalue les alertes (résout LOW_STOCK / OUT_OF_STOCK si le stock remonte)
            RM->>DB: INSERT AuditLog (STOCK_MOVEMENT)
            S->>DB: UPDATE ligne SET quantity_received = quantity_received + 120
        end
        S->>S: refresh_order_status : statut dérivé des lignes
        alt Au moins une ligne incomplète et au moins une unité reçue
            S->>DB: status = PARTIALLY_RECEIVED, received_at reste NULL
            Note over S,DB: Les restes (80 riz, 60 huile) comptent toujours dans la position de stock du réapprovisionnement
        else Toutes les lignes complètes
            S->>DB: status = RECEIVED, received_at = date de cette réception
            Note over S,DB: ordered_at vers received_at alimente le délai mesuré du fournisseur
        end
        S->>DB: INSERT AuditLog (PO_RECEIVE, quantités par ligne, statut avant / après)
        S->>DB: COMMIT
        S-->>V: PurchaseOrder
        V-->>N: 200 PurchaseOrderDetail (lines, receptions)
        N-->>B: 200
        B->>B: Invalide commande, produits concernés, mouvements, alertes, dashboard
        B-->>G: Toast « Réception enregistrée : 120 unités. Commande partiellement reçue. »
    end
```

---

## 4. Exécution d'une analyse

Déclenchement manuel par l'Administrateur (ou nocturne par Celery beat, `triggered_by =
NULL`). La chaîne `ALL` enchaîne les quatre modules, chacun utilisant le résultat du
précédent. Chaque tâche Celery exécute **une seule étape** puis met en file la suivante,
lue dans les enregistrements `AnalyticsRun` (pas de `chain()` Celery) : une étape est
petite, idempotente (elle remplace ses propres résultats) et reprise si le worker meurt
(`acks_late`).

<!-- diagram: seq-analytics-run -->
```mermaid
sequenceDiagram
    autonumber
    actor A as Administrateur
    participant B as Navigateur
    participant N as BFF Next.js
    participant V as AnalyticsRunViewSet
    participant RS as AnalyticsRunService
    participant DB as PostgreSQL
    participant R as Redis
    participant W as Worker Celery
    participant BT as Celery beat

    A->>B: /analyses, « Lancer l'analyse », module ALL
    B->>N: POST /api/backend/analytics/runs/ {module ALL}
    N->>V: POST analytics/runs/
    V->>V: IsAdmin (Gestionnaire → 403)
    V->>RS: trigger_run(ALL, user, parameters)
    RS->>DB: INSERT AnalyticsRun ALL (QUEUED) + 4 étapes enfants (parent_id)
    alt Exécution active du même module (index unique partiel)
        DB-->>RS: IntegrityError
        RS-->>V: RunAlreadyActiveError(active_run_id)
        V-->>N: 409 « Une analyse est déjà en cours (exécution n° 87). »
    else Aucune exécution active
        RS->>DB: INSERT AuditLog (ANALYTICS_RUN)
        RS->>R: execute_run(89) après commit (première étape)
        RS-->>V: AnalyticsRun
        V-->>N: 202 {id 88, status QUEUED, steps}
        N-->>B: 202
    end

    par Exécution dans le worker
        R->>W: execute_run(89) — ABC_XYZ
        W->>DB: Étape RUNNING, lit la demande (data.py)
        W->>W: abc_xyz.classify (pandas)
        W->>DB: Remplace les ProductClassification de l'étape, Alert CLASS_CHANGE si un produit A change, étape SUCCESS
        W->>DB: Étape suivante QUEUED du parent ?
        W->>R: execute_run(90)
        R->>W: execute_run(90) — FORECAST
        W->>W: ModelSelector par produit (backtest à origine glissante, WAPE vs naïf)
        W->>DB: INSERT Forecast (prévision, intervalle 80 %, métriques, explication)
        R->>W: execute_run(91) — REPLENISHMENT
        W->>W: SS, ROP, EOQ, priorité, budget, PolicySimulator
        W->>DB: INSERT Recommendation (rationale en français, simulation)
        R->>W: execute_run(92) — ANOMALIES
        W->>W: Règles + IsolationForest + LOF, ensemble, empreintes déjà connues ignorées
        W->>DB: INSERT Anomaly (risk_level, contributing_factors)
        W->>DB: Plus d'étape en attente : run ALL SUCCESS, summary (par module), finished_at
    and Suivi par le navigateur (toutes les 2 s tant que QUEUED ou RUNNING)
        loop refetchInterval 2000 ms
            B->>N: GET /api/backend/analytics/runs/88/
            N->>V: GET analytics/runs/88/
            V->>DB: SELECT run + étapes
            V-->>B: 200 {status RUNNING, steps: ABC_XYZ SUCCESS, FORECAST RUNNING}
        end
    end

    alt Une étape échoue
        W->>DB: Étape FAILED (error), étapes suivantes FAILED « Étape précédente en échec », run ALL FAILED
        Note over W,DB: Les résultats des exécutions réussies précédentes restent ceux affichés
        B-->>A: Statut « Échouée » et message d'erreur
    else Toutes les étapes réussissent
        B->>B: Invalide les requêtes analytics, dashboard, produits
        B-->>A: Toast « Analyses terminées en 48 s. »
    end

    Note over BT,R: Chaque nuit à 02:00
    BT->>R: nightly_analytics()
    R->>W: Lit SystemSettings.nightly_analytics_enabled, trigger_run(ALL, user = NULL)
    Note over W,DB: Une exécution restée QUEUED / RUNNING plus de 30 min (worker arrêté) est marquée FAILED « Interrompue » avant tout nouveau déclenchement
```

Les listes `analytics/*` renvoient par défaut les résultats de la **dernière exécution
réussie** de chaque module : un calcul en cours ou échoué ne vide jamais les pages.

---

## 5. Vérification d'une anomalie

<!-- diagram: seq-anomaly-review -->
```mermaid
sequenceDiagram
    autonumber
    actor G as Gestionnaire
    participant B as Navigateur
    participant N as BFF Next.js
    participant V as AnomalyViewSet
    participant S as AnomalyService
    participant AU as AuditService
    participant DB as PostgreSQL

    G->>B: Notification « Anomalie à risque élevé » vers /anomalies/401
    B->>N: GET /api/backend/analytics/anomalies/401/
    N->>V: GET analytics/anomalies/401/
    V->>DB: SELECT anomaly + product, movement, user, related_movements
    V-->>B: 200 AnomalyDetail (explication, facteurs, mouvement)
    B->>N: GET /api/backend/products/12/movements/?date_from=...
    N-->>B: 200 mouvements récents (graphique avec l'anomalie en évidence)
    G->>B: Statut « Justifiée », commentaire « Commande exceptionnelle du client Atlas »
    B->>N: POST /api/backend/analytics/anomalies/401/review/ {status JUSTIFIED, comment}
    N->>V: POST analytics/anomalies/401/review/
    V->>V: ReviewSerializer (statut différent de NEW, commentaire obligatoire si JUSTIFIED / FALSE_POSITIVE)
    alt Commentaire manquant
        V-->>N: 400 {errors: {comment: ["Le commentaire est obligatoire pour une anomalie justifiée."]}}
        N-->>B: 400
    else Valide
        V->>S: review(401, JUSTIFIED, comment, user)
        S->>DB: BEGIN, SELECT anomaly FOR UPDATE
        S->>DB: UPDATE status, review_comment, reviewed_by, reviewed_at
        S->>AU: log(user, ANOMALY_REVIEW, anomaly, {status: [NEW, JUSTIFIED]})
        AU->>DB: INSERT core_auditlog
        S->>DB: COMMIT
        V-->>N: 200 AnomalyDetail
        N-->>B: 200
        B->>B: Invalide anomalies, notifications, dashboard
        B-->>G: Toast « Anomalie marquée comme justifiée. »
    end
    Note over S,DB: Prochaine exécution ANOMALIES : le mouvement est exclu de l'entraînement ML et l'empreinte empêche un nouveau signalement pour la même raison
```

---

## 6. Création des commandes depuis des recommandations

Sur `/reapprovisionnement`, l'utilisateur sélectionne des recommandations puis clique
« Créer les commandes » : le service crée **une commande par fournisseur**, avec **une
ligne par recommandation**, dans une seule transaction. Exemple : 3 recommandations, dont 2
pour des produits du fournisseur n° 3 et 1 pour le fournisseur n° 7 → 2 commandes.

<!-- diagram: seq-order-from-recommendation -->
```mermaid
sequenceDiagram
    autonumber
    actor G as Gestionnaire
    participant B as Navigateur
    participant N as BFF Next.js
    participant V as RecommendationViewSet
    participant RS as RecommendationService
    participant IS as InventoryService
    participant DB as PostgreSQL

    G->>B: /reapprovisionnement, coche 3 recommandations, « Créer les commandes »
    B-->>G: Dialogue récapitulatif groupé par fournisseur (quantités et coûts modifiables, total)
    G->>B: Confirme
    B->>N: POST /api/backend/analytics/recommendations/create-orders/ {items: [{recommendation 1204}, {recommendation 1207, quantity 90}, {recommendation 1213}]}
    N->>V: POST analytics/recommendations/create-orders/
    V->>V: CreateOrdersSerializer (liste non vide, pas de doublon, quantités > 0)
    V->>RS: create_orders_from_recommendations(items, user, expected_at, notes)
    RS->>DB: BEGIN, SELECT recommendations FOR UPDATE (ordre des id)
    alt Une recommandation n'est pas OPEN, ou une exécution plus récente existe
        RS->>DB: ROLLBACK
        RS-->>V: InvalidStateError
        V-->>N: 409 « La recommandation PRD-00015 a déjà été traitée ou n'est plus à jour. Aucune commande créée. »
        N-->>B: 409
        B-->>G: Message et rechargement de la liste
    else Produit ou fournisseur archivé
        RS->>DB: ROLLBACK
        RS-->>V: ArchivedObjectError
        V-->>N: 409
    else Valide
        RS->>RS: Regroupe par fournisseur principal du produit
        loop Pour chaque fournisseur (n° 3 puis n° 7)
            RS->>IS: create_purchase_order(supplier, lines = une par recommandation, user, expected_at)
            IS->>DB: Numéro suivant CMD-2026-NNNN, INSERT PurchaseOrder PENDING
            IS->>DB: INSERT PurchaseOrderLine (recommendation_id unique) pour chaque ligne
            IS->>DB: INSERT AuditLog (CREATE purchase order)
        end
        RS->>DB: UPDATE recommendations status ORDERED, decided_by, decided_at
        RS->>DB: INSERT AuditLog (RECOMMENDATION_ORDER) par recommandation
        RS->>DB: COMMIT
        RS-->>V: 2 PurchaseOrder
        V-->>N: 201 {orders: [CMD-2026-0312, CMD-2026-0313]}
        N-->>B: 201
        B->>B: Invalide recommandations, commandes, produits, dashboard
        B-->>G: Toast « 2 commandes créées : CMD-2026-0312, CMD-2026-0313. » avec liens
    end
    Note over IS,DB: Les quantités commandées entrent dans pending_qty, donc dans la position de stock du prochain calcul
```
