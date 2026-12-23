# Architecture technique — SmartStock

> Document de conception (phase 2). Il décrit les composants, leurs responsabilités, les
> flux de requêtes, l'authentification, l'exécution des analyses et les décisions
> d'architecture. Les modèles sont détaillés dans `docs/uml/class-diagram.md` et
> `docs/database/erd.md`, l'API dans `docs/api/endpoints.md`, les scénarios dans
> `docs/uml/sequences.md`.

---

## 1. Vue d'ensemble

SmartStock est une application web **API-first** : un frontend Next.js qui ne fait
qu'afficher, une API Django REST Framework qui porte toutes les règles métier, les
autorisations et les analyses, une base PostgreSQL, et des workers Celery pour les calculs
longs.

<!-- diagram: arch-overview -->
```mermaid
flowchart LR
    classDef ext fill:#f4f4f5,stroke:#71717a,color:#18181b
    classDef web fill:#f0fdfa,stroke:#0f766e,color:#18181b
    classDef api fill:#ffffff,stroke:#0f766e,stroke-width:2px,color:#18181b
    classDef data fill:#fafafa,stroke:#3f3f46,color:#18181b

    U["Navigateur<br/>(Chrome, Firefox, Safari, Edge)"]:::ext

    subgraph FE["frontend — Next.js 16 (:3000)"]
        RSC["Pages App Router<br/>Server Components"]:::web
        CC["Client Components<br/>TanStack Query, Chart.js"]:::web
        PX["src/proxy.ts<br/>redirection sans session"]:::web
        BFF["Route handlers BFF<br/>/api/auth/*<br/>/api/backend/[...path]"]:::web
    end

    subgraph BE["backend — Django 5.2 + DRF (:8000, gunicorn)"]
        V["Vues / ViewSets DRF<br/>permissions, sérialiseurs"]:::api
        SV["Services et sélecteurs<br/>inventory, catalog, analytics..."]:::api
        AN["Analytics<br/>pandas, NumPy, scikit-learn"]:::api
        RP["Rapports<br/>ReportLab, openpyxl, Matplotlib"]:::api
        SC["OpenAPI<br/>drf-spectacular"]:::api
    end

    subgraph JOBS["Tâches asynchrones"]
        W["Worker Celery"]:::api
        BT["Celery beat<br/>02:00 analyses nocturnes"]:::api
    end

    PG[("PostgreSQL 16 (:5432)")]:::data
    RD[("Redis (:6379)<br/>broker + résultats")]:::data

    U -- "HTTPS, cookies httpOnly" --> PX
    PX --> RSC
    U -- "fetch /api/*" --> BFF
    CC -. "s'exécute dans" .- U
    RSC -- "Bearer access (cookie lu côté serveur)" --> V
    BFF -- "Bearer access" --> V
    V --> SV
    SV --> AN
    V --> RP
    SV -- "ORM, transactions, SELECT FOR UPDATE" --> PG
    SV -- "apply_async" --> RD
    RD --> W
    BT --> RD
    W --> AN
    W -- "résultats d'analyse" --> PG
    SC -. "npm run gen:api" .-> CC
```

---

## 2. Rôle de chaque composant

| Composant | Rôle | Ne fait pas |
|---|---|---|
| **Next.js 16** (App Router, TypeScript strict) | Rendu des pages françaises (`/tableau-de-bord`, `/produits`…), Server Components pour les premières données (tableau de bord rendu côté serveur), Client Components pour l'interactivité (tableaux, formulaires, graphiques Chart.js), **BFF** : seul détenteur des jetons JWT, posés en cookies `httpOnly` ; `src/proxy.ts` redirige vers `/connexion` sans session et masque les routes Admin à un Gestionnaire | Aucun calcul métier (stock, alertes, prévisions, coûts) : il affiche ce que renvoie l'API. Aucune donnée fictive. Aucun jeton en `localStorage` |
| **Django 5.2 + DRF** | Toutes les règles métier (services), toutes les autorisations (classes de permission sur chaque endpoint), validation des entrées (sérialiseurs), format d'erreur unique, journal d'audit, rapports PDF / Excel, schéma OpenAPI (drf-spectacular) qui sert de contrat au frontend, admin Django pour l'exploitation | Pas de rendu HTML applicatif (hors admin) ; pas de calcul long dans une requête HTTP |
| **PostgreSQL 16** | Source de vérité : données, contraintes d'intégrité (`CHECK quantity >= 0`, unicité partielle des alertes ouvertes et des exécutions actives), verrous de ligne (`SELECT … FOR UPDATE`), triggers d'immuabilité (mouvements, audit), index trigrammes pour la recherche | — |
| **Celery worker** | Exécute les modules d'analyse (ABC/XYZ, prévision, réapprovisionnement, anomalies), la chaîne `ALL`, le remplissage des valeurs réelles des prévisions | Pas d'accès direct aux requêtes HTTP ; il lit et écrit uniquement via l'ORM (`analytics/services/data.py`) |
| **Celery beat** | Planification : `nightly_analytics` à 02:00 (si activé dans `SystemSettings`), `backfill_forecast_actuals` chaque lundi à 01:00 | — |
| **Redis** | Broker des messages Celery et stockage des résultats de tâches (expiration 24 h), base 0 ; cache Django (base 1) qui partage les compteurs de limitation de débit (connexion : 5 essais / minute) entre les processus de l'API. L'état métier d'une exécution est dans `AnalyticsRun` (PostgreSQL), pas dans Redis | Pas de cache de données métier ni de session (les sessions sont des JWT) |

Déploiement (`docker-compose.yml`) : services `db`, `redis`, `backend` (serveur Django
avec le code monté en local ; l'image lance gunicorn + whitenoise pour l'admin en
production), `worker`, `beat`, `frontend` (image Next.js `standalone`, utilisateur non
root). Chaque service a un healthcheck et démarre quand ses dépendances sont saines
(`depends_on: service_healthy`). En développement, le frontend tourne en natif
(`npm run dev`) et les autres services dans Docker. Tous les paramètres viennent de `.env` (django-environ côté Django, variables
d'environnement côté Next.js) ; `.env.example` est complet.

---

## 3. Organisation du code

**Backend** (`backend/apps/`), une application Django par domaine :

| App | Contenu |
|---|---|
| `core` | `SystemSettings`, `AuditLog`, permissions (`IsAdmin`, `IsAdminOrReadOnly`, `IsAuthenticatedStaff`), pagination, gestionnaire d'exceptions, énumérations partagées, `health/` |
| `accounts` | `User` personnalisé (email comme identifiant, `role`), endpoints `auth/` et `users/` |
| `catalog` | `Category`, `Supplier`, `Product` |
| `inventory` | `StockMovement`, `PurchaseOrder`, `PurchaseOrderLine`, `Alert`, services `record_movement`, `create_purchase_order`, `receive_purchase_order` |
| `analytics` | `AnalyticsRun`, `Forecast`, `Recommendation`, `Anomaly`, `ProductClassification`, services de calcul, tâches Celery |
| `dashboard` | Sélecteurs agrégés en lecture seule |
| `reports` | Constructeurs de rapports et moteurs de rendu JSON / PDF / Excel |

Dans chaque app : `models.py`, `services.py` (toutes les écritures), `selectors.py`
(lectures complexes), `serializers.py`, `views.py`, `permissions.py`, `filters.py`,
`urls.py`, `admin.py`, `tests/`.

Règles de couches :

```
Vue DRF (mince) → Sérialiseur (validation) → Service / sélecteur → ORM → PostgreSQL
                                                   │
                                                   └→ Fonctions d'analyse pures (DataFrame → DataFrame)
```

- Aucune logique métier dans les vues, sérialiseurs ou signaux : les services sont appelés explicitement.
- Les fonctions d'analyse ne touchent pas l'ORM ; seul `analytics/services/data.py` convertit les querysets en DataFrames et écrit les résultats.
- Chaque liste utilise `select_related` / `prefetch_related` ; les tests vérifient le nombre de requêtes.

**Frontend** (`frontend/src/`) : `app/` (routes françaises, groupes `(auth)` et `(app)`,
route handlers BFF), `components/` (ui shadcn, layout, data-table, charts),
`features/<domaine>/` (composants, hooks TanStack Query, schémas Zod, colonnes),
`lib/api/` (client openapi-fetch, `schema.d.ts` généré, fabriques de clés de requête),
`lib/format.ts` (nombres, MRU, dates fr-FR).

---

## 4. Flux de requêtes

### 4.1 Page rendue côté serveur (premier affichage)

1. Le navigateur demande `/tableau-de-bord` avec ses cookies.
2. `src/proxy.ts` vérifie la présence du cookie de session ; sinon redirection vers `/connexion?next=/tableau-de-bord`.
3. Le Server Component lit `ss_access` côté serveur et appelle directement `GET /api/v1/dashboard/summary/` avec `Authorization: Bearer`.
4. Le HTML arrive avec les données ; TanStack Query est hydraté et prend le relais pour les rafraîchissements.

### 4.2 Interaction côté client

1. Un Client Component appelle `/api/backend/<chemin>` (même origine, cookies envoyés automatiquement, pas de CORS).
2. Le proxy BFF ajoute `Authorization: Bearer <access>` et relaie vers `/api/v1/<chemin>` : méthode, corps, statut, `Content-Type` et `Content-Disposition` (téléchargement des rapports).
3. Sur 401, le BFF rafraîchit **une fois** (`auth/refresh/`), rejoue la requête et renvoie les nouveaux cookies ; si le rafraîchissement échoue, il efface les cookies et le client redirige vers `/connexion`.
4. Les mutations invalident exactement les requêtes liées (ex. un mouvement invalide le produit, ses mouvements, les alertes, le résumé du tableau de bord et les notifications). Pas de mise à jour optimiste des quantités.

### 4.3 Écriture métier (ex. sortie de stock)

Vue → sérialiseur → `record_movement` dans `transaction.atomic()` : verrou de ligne
`SELECT … FOR UPDATE`, contrôle du stock (409 `InsufficientStockError`), mise à jour de la
quantité, mouvement avec `quantity_after`, réévaluation des alertes, `AuditLog` — tout ou
rien. Voir `docs/uml/sequences.md` § 2.

### 4.4 Interrogations périodiques

| Donnée | Fréquence | Endpoint |
|---|---|---|
| Notifications (cloche) | 60 s | `notifications/summary/` |
| Statut d'une exécution d'analyse | 2 s tant que `QUEUED` / `RUNNING` | `analytics/runs/{id}/` |

---

## 5. Authentification et autorisations

| Élément | Choix |
|---|---|
| Identifiant | Email (unique, insensible à la casse) + mot de passe (validateurs Django, hachage PBKDF2) |
| Jetons | SimpleJWT : accès 15 min, rafraîchissement 7 jours, **rotation** et **liste noire** (`token_blacklist`) |
| Stockage | Cookies `ss_access` et `ss_refresh` posés par le BFF : `httpOnly`, `Secure` (en production), `SameSite=Lax`, `Path=/`. Jamais de jeton accessible au JavaScript ni en `localStorage` |
| CSRF | Les requêtes d'écriture passent par les route handlers de même origine ; `SameSite=Lax` bloque l'envoi des cookies sur les requêtes POST intersites ; le BFF refuse en plus toute requête d'écriture dont l'en-tête `Origin` ne correspond pas à l'application |
| Déconnexion | `auth/logout/` met le refresh en liste noire ; le BFF efface les cookies |
| Changement de mot de passe, désactivation | Révocation de tous les refresh de l'utilisateur |
| Limitation | `auth/login/` : 5 tentatives / minute / IP ; global : 120 requêtes / minute / utilisateur |
| Autorisations | Appliquées **par l'API** sur chaque endpoint (`IsAuthenticatedStaff`, `IsAdminOrReadOnly`, `IsAdmin`) ; le frontend masque seulement ce qu'un rôle ne peut pas utiliser (confort, pas sécurité) |
| Traçabilité | `LOGIN`, `LOGIN_FAILED`, `LOGOUT`, `PASSWORD_CHANGE` dans `AuditLog` |

Matrice complète : `docs/api/endpoints.md` § 15 ; testée par
`apps/core/tests/test_permissions_matrix.py::test_endpoint_role_matrix`.

Sécurité complémentaire : secrets uniquement dans `.env` ; en production `DEBUG = False`,
`ALLOWED_HOSTS` strict, HSTS, cookies sécurisés ; aucune requête SQL construite par
concaténation ; toute entrée validée par un sérialiseur ; Swagger UI réservé aux
administrateurs en production.

---

## 6. Exécution et stockage des analyses

### 6.1 Déclenchement

| Source | Mécanisme | `triggered_by` |
|---|---|---|
| Administrateur | `POST analytics/runs/ {module}` → **202** avec l'identifiant | l'utilisateur |
| Planification | Celery beat → `nightly_analytics` à 02:00 si `nightly_analytics_enabled` | `NULL` |
| Ligne de commande | `compute_abc_xyz`, `run_forecasts`, `compute_replenishment`, `detect_anomalies`, `run_all_analytics`, `evaluate_models` (mêmes services) | `NULL` |
| Données de démonstration | `seed_demo_data` termine par `run_all_analytics` | `NULL` |

### 6.2 Déroulement

1. `AnalyticsRunService.trigger_run` crée l'`AnalyticsRun` (`QUEUED`) — et pour `ALL`, quatre étapes enfants (`parent_id`) — puis publie la tâche **après commit** (`transaction.on_commit`), pour que le worker trouve toujours la ligne.
2. Unicité : l'index unique partiel `run_one_active_per_module` (`status IN ('QUEUED','RUNNING')`) garantit en base une seule exécution active par module ; une chaîne `ALL` active bloque aussi le lancement d'un module isolé (contrôle du service) → **409**.
3. `ALL` = `chain(run_abc_xyz → run_forecasts → run_replenishment → run_anomalies)` : la prévision utilise les profils de demande de la classification ; le réapprovisionnement utilise les prévisions et les classes ABC (taux de service) ; les anomalies s'exécutent en dernier sur l'historique des mouvements.
4. Chaque tâche : statut `RUNNING` + `started_at` → lecture des données (`data.py`) → calcul pur (pandas / NumPy / scikit-learn) → écriture des résultats en **une transaction** (`bulk_create`) → `SUCCESS`, `summary`, `finished_at`. En cas d'exception : `FAILED` + `error`, les étapes suivantes passent à `FAILED` (« Étape précédente en échec »).
5. Le frontend interroge `analytics/runs/{id}/` toutes les 2 s et affiche l'avancement par étape.

### 6.3 Stockage et lecture

- Chaque résultat (`ProductClassification`, `Forecast`, `Recommendation`, `Anomaly`) est rattaché à son `AnalyticsRun` (date, paramètres effectifs copiés de `SystemSettings`, métriques dans `summary`) : un résultat est toujours **daté et reproductible** (cahier §7 Traçabilité).
- Les résultats ne sont jamais écrasés : l'historique des classes ABC/XYZ et des prévisions passées (prévision vs réel) en découle.
- Les endpoints de lecture renvoient par défaut la **dernière exécution réussie** de chaque module (index `run_module_status_finished_ix`) ; une exécution en cours ou échouée ne vide jamais une page.
- Les anomalies sont dédupliquées par `fingerprint` (unique) et gardent leur statut de vérification entre les exécutions.
- `backfill_forecast_actuals` renseigne `actual_qty` quand la semaine prévue est écoulée.
- Celery s'exécute de façon synchrone dans les tests (`CELERY_TASK_ALWAYS_EAGER = True`).

### 6.4 Principes de modélisation (cahier §7 Précision, §10)

- Toute prévision est une **estimation** avec un intervalle à 80 % et une mention explicite dans l'interface.
- Chaque modèle est comparé à une référence naïve par backtest à origine glissante (découpage chronologique, jamais aléatoire) ; s'il ne la bat pas sur la WAPE, la référence est retenue.
- Historique < 8 semaines → modèle global, « confiance faible ».
- Chaque résultat porte une explication courte en français, affichée telle quelle.
- Évaluation hors ligne : `evaluate_models` produit `docs/evaluation/report.md` (métriques des modèles par profil de demande, précision / rappel / F1 des anomalies sur anomalies injectées, simulation de politique, matrice ABC/XYZ).

---

## 7. Fiabilité et performance

| Exigence | Mesure |
|---|---|
| Cohérence des quantités (§7 Fiabilité) | `record_movement` seul point d'écriture, transaction + verrou de ligne, `CHECK quantity >= 0`, mouvements immuables (trigger), contrôle de cohérence (stock recalculé depuis les mouvements) exécuté par `seed_demo_data` et par le détecteur `STOCK_INCONSISTENCY` |
| Affichage rapide (§7 Performance) | Index composites sur les mouvements, index trigrammes pour la recherche, pagination (25 par défaut, 100 max), annotations SQL au lieu de calculs Python, aucune requête N+1 (tests de nombre de requêtes), calculs lourds en Celery, premier rendu du tableau de bord côté serveur — objectif < 1 s avec les données de démonstration |
| Traçabilité (§7) | `AuditLog` immuable écrit dans la transaction de chaque écriture ; `AnalyticsRun` pour chaque calcul ; décisions sur recommandations et anomalies horodatées et attribuées |
| Supervision | `GET health/` (base et Redis) utilisé par le healthcheck Docker |
| Compatibilité (§7) | Suite E2E Playwright complète sur Chromium ; suite courte (connexion, tableau de bord, mouvement, rapport) sur Firefox et WebKit ; contrôle d'accessibilité `@axe-core/playwright` sur chaque page principale |
| Fuseau horaire | `TIME_ZONE = "Africa/Nouakchott"`, horodatages stockés en UTC ; jours et heures ouvrés dans `SystemSettings` |

---

## 8. Décisions d'architecture

| # | Décision | Raison |
|--:|---|---|
| D1 | PostgreSQL au lieu de SQLite (cahier §8) | Verrous de ligne (`SELECT FOR UPDATE`) pour la cohérence du stock sous accès concurrent, contraintes partielles, `jsonb`, index trigrammes, accès concurrent du worker et de l'API |
| D2 | API REST Django + frontend Next.js au lieu de templates Django + Bootstrap (cahier §8) | Architecture API-first professionnelle : contrat OpenAPI, types TypeScript générés, interface riche et réactive ; Python, Django, pandas, NumPy, scikit-learn, Chart.js et Matplotlib sont conservés |
| D3 | Tailwind CSS + shadcn/ui au lieu de Bootstrap | Intégration native avec React / Next.js, système de design cohérent et accessible (Radix) |
| D4 | Celery + Redis pour les analyses | Les calculs (backtests de plusieurs modèles par produit) prennent des dizaines de secondes : ils ne doivent pas bloquer les requêtes (§7 Performance) |
| D5 | BFF Next.js et cookies `httpOnly` | Le navigateur ne voit jamais de jeton : protection contre le vol de jeton par XSS ; même origine, donc pas de CORS |
| D6 | Contrat = schéma OpenAPI généré, types frontend générés (`npm run gen:api`) | Une seule source de vérité ; toute dérive entre API et interface casse la compilation TypeScript |
| D7 | `record_movement` seul point de modification du stock, mouvements immuables | Cahier §5.5, §7 Fiabilité, §10 « enregistrées et vérifiables » : une erreur se corrige par un ajustement commenté, l'historique reste intact |
| D8 | Ajout de `PurchaseOrder` (plusieurs lignes `PurchaseOrderLine`, statut dérivé des lignes) et de `lead_time_days` | Cahier §6.2 : prise en compte des commandes en attente et du délai de livraison (mesuré de `ordered_at` à `received_at`) ; une commande par fournisseur, comme dans la réalité, d'où « Créer les commandes » qui regroupe les recommandations par fournisseur |
| D9 | Ajout d'`AnalyticsRun` | Cahier §7 Traçabilité et Précision : chaque résultat est daté, paramétré, évalué, et l'historique est conservé |
| D10 | Ajout d'`AuditLog` et de `SystemSettings` | §7 Traçabilité ; §4 « Gérer les paramètres du système » (seuils, taux de service, coûts, budget) |
| D11 | Demande = sorties `SALE` + `INTERNAL_USE` | Les pertes et retours fournisseur ne sont pas de la demande : ils fausseraient les prévisions ; la détection d'anomalies les utilise |
| D12 | « Supprimer » un objet avec historique = archiver | Conserver la traçabilité ; suppression physique seulement si rien ne référence l'objet |
| D13 | Résultats d'analyse jamais écrasés, lecture de la dernière exécution réussie | Historique (classes, prévision vs réel) et pages jamais vides pendant un calcul |
| D14 | Règles explicables + modèles ML combinés pour les anomalies | Le gestionnaire doit comprendre pourquoi une opération est signalée (§6.3 « détails pour vérification ») tout en détectant des combinaisons inhabituelles que les règles ne voient pas |
| D15 | Contraintes et triggers en base en plus des contrôles Python | Défense en profondeur : même un script ou l'admin Django ne peut pas rendre le stock négatif ni modifier l'historique |
