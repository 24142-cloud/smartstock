# SmartStock

Plateforme de gestion de stock intelligente pour un commerce ou un entrepôt : produits,
catégories, fournisseurs, mouvements de stock, commandes fournisseurs, alertes, tableau de
bord et rapports, plus quatre modules d'analyse — prévision de la demande, optimisation du
réapprovisionnement, détection d'anomalies et classification ABC/XYZ.

Chaque écran répond à une question concrète du gestionnaire : *qu'est-ce qui va manquer ?
que faut-il commander, combien et quand ? qu'est-ce qui semble anormal ? quels produits
comptent le plus ?*

> Projet universitaire (cours de Python). Le cahier des charges est dans
> [`docs/cahier-des-charges.md`](docs/cahier-des-charges.md).

---

## Architecture

```
Navigateur ──► Next.js (frontend, :3000) ──► API Django REST (backend, :8000) ──► PostgreSQL (:5432)
                                                     │
                                                     └──► Celery worker + beat ◄──► Redis (:6379)
```

| Partie | Technologies |
|---|---|
| `backend/` | Python 3.13, Django 5.2 LTS, Django REST Framework, SimpleJWT, drf-spectacular, django-filter, PostgreSQL 18, Celery + Redis, pandas, NumPy, scikit-learn, Matplotlib |
| `frontend/` | Next.js 16 (App Router, TypeScript strict), Tailwind CSS 4 + shadcn/ui (Radix), TanStack Query, next-themes |
| Qualité | ruff, pyright, pytest (couverture ≥ 85 %) ; ESLint, Prettier, Vitest + Testing Library + MSW, Playwright + axe ; GitHub Actions ; pre-commit |

- L'API possède toutes les règles métier, les permissions et les calculs ; le frontend
  affiche ce qu'elle renvoie.
- Le contrat est le schéma OpenAPI ([`docs/api/openapi.yaml`](docs/api/openapi.yaml)) ;
  les types TypeScript en sont générés (`npm run gen:api`).
- Authentification JWT dans des cookies `httpOnly` posés par Next.js (BFF) : le navigateur
  ne voit jamais de jeton.
- Les analyses longues tournent dans Celery ; Celery beat les relance chaque nuit à 02:00.

Détails : [`docs/technical/architecture.md`](docs/technical/architecture.md).

---

## Prérequis

| Outil | Version | Pour |
|---|---|---|
| Docker Desktop (Compose v2) | 4.x récent | PostgreSQL, Redis, backend, worker, beat (et le frontend en mode « tout Docker ») |
| Node.js | 24 LTS (22.12 minimum) | Frontend en développement |
| Git | 2.x | — |
| Python + `pre-commit` (facultatif) | 3.12+ | Hooks Git (`pip install pre-commit`) |

Sous Windows : Docker Desktop avec le backend WSL 2. Le dépôt force les fins de ligne LF
(`.gitattributes`), y compris pour les fichiers lus dans les conteneurs Linux.

---

## Première installation

```bash
git clone <url-du-dépôt> smartstock && cd smartstock
cp .env.example .env            # valeurs de développement prêtes à l'emploi

# Services backend dans Docker
docker compose up -d --build db redis backend worker beat
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py seed_demo_data --months 18 --seed 42   # données et comptes de démonstration

# Frontend en natif (rechargement rapide)
cd frontend
npm ci
npm run dev                     # http://localhost:3000
```

Hooks Git (facultatif, recommandé) : `pip install pre-commit && pre-commit install`
(le hook Prettier utilise `frontend/node_modules`, donc après `npm ci`).

### Tout lancer dans Docker (enseignant / démonstration)

```bash
cp .env.example .env
docker compose up --build       # http://localhost:3000, API sur http://localhost:8000
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py seed_demo_data --months 18 --seed 42
```

### Données de démonstration

`seed_demo_data` crée une entreprise réaliste — un grossiste de Nouakchott, « Comptoir
Ennour » : 8 catégories, 10 fournisseurs (+222, délais propres à chacun), 63 produits
en MRU — puis rejoue 18 mois d'activité jusqu'à aujourd'hui (une quinzaine de secondes) :

- environ 50 000 mouvements saisis par cinq personnes pendant les jours et heures ouvrés
  (Paramètres), avec les pics du Ramadan, de la Tabaski et de l'été aux vraies dates ;
- des commandes passées au seuil, reçues après le délai réel du fournisseur (parfois en
  retard, partiellement ou annulées), quelques-unes encore en cours ;
- des ruptures occasionnelles, les alertes et le journal d'audit qui en découlent ;
- environ 1,5 % d'anomalies injectées, listées dans
  `docs/evaluation/injected_anomalies.csv` (vérité terrain de l'évaluation).

Avec `--end-date AAAA-MM-JJ`, l'historique s'arrête à la fin des heures ouvrées de ce
jour : la même graine et la même date donnent exactement les mêmes données et le même
`injected_anomalies.csv`, quel que soit le jour où la commande est lancée. L'évaluation
(Phase 8) utilise toujours :

```bash
docker compose exec backend python manage.py seed_demo_data --months 18 --seed 42 --end-date 2026-12-24 --reset
```

Sans `--end-date`, l'historique va jusqu'à maintenant (pratique pour une démonstration du
jour). `--reset` vide les données
existantes et recommence (les identifiants repartent de 1) ; sans lui, la commande
refuse une base qui contient déjà des données. Elle est refusée avec les réglages de
production et se termine par un contrôle de cohérence (stock = somme des mouvements,
commandes, alertes, journal). Options : `--months`, `--seed`, `--end-date`, `--products`,
`--anomalies-csv`, `--password`.

### Comptes de démonstration

`seed_demo_data` (ou `create_demo_accounts`, pour les seuls comptes administrateur et
gestionnaire) crée ou remet à zéro les comptes et affiche leurs identifiants. Le mot de
passe est celui de `DEMO_PASSWORD` dans `.env` (`--password` pour en choisir un autre).

| Rôle | Email | Mot de passe |
|---|---|---|
| Administrateur | `admin@smartstock.mr` | valeur de `DEMO_PASSWORD` |
| Gestionnaire de stock | `gestionnaire@smartstock.mr` | valeur de `DEMO_PASSWORD` |
| Gestionnaires (équipe) | `fatimetou@`, `cheikh@`, `aichetou@smartstock.mr` | valeur de `DEMO_PASSWORD` |

Un mot de passe oublié est réinitialisé par un administrateur (page Utilisateurs →
« Définir le mot de passe »).

---

## Adresses utiles

| URL | Contenu |
|---|---|
| http://localhost:3000 | Application |
| http://localhost:8000/api/docs/ | Documentation interactive de l'API (Swagger UI) |
| http://localhost:8000/api/schema/ | Schéma OpenAPI |
| http://localhost:8000/api/v1/health/ | État du service (PostgreSQL et Redis) |
| http://localhost:8000/admin/ | Administration Django |

---

## Commandes courantes

```bash
docker compose ps                               # état et santé des services
docker compose logs -f backend worker           # journaux
docker compose exec backend python manage.py makemigrations
docker compose exec backend python manage.py migrate
docker compose restart worker beat              # après une modification des tâches Celery
docker compose stop                             # arrêter (les données sont conservées)
```

> ⚠️ Ne jamais lancer `docker compose down -v` : l'option `-v` supprime le volume de la
> base de données.

Après toute modification de l'API, exporter le schéma puis régénérer les types :

```bash
docker compose exec -T backend python manage.py spectacular --format openapi --validate > docs/api/openapi.yaml
cd frontend && npm run gen:api
```

---

## Tests et vérifications

Backend (dans le conteneur) :

```bash
docker compose exec backend ruff check . --fix
docker compose exec backend ruff format .
docker compose exec backend pyright
docker compose exec backend pytest --cov
```

Frontend :

```bash
cd frontend
npm run lint
npm run format:check
npm run typecheck
npm run test                     # Vitest
npm run build
npx playwright install           # une seule fois : navigateurs de test
npm run test:e2e                 # Playwright sur le build de production
npm run test:design              # /design : accessibilité, clavier, captures d'écran
```

Les tests E2E n'écrivent jamais dans la base de développement : `npm run test:e2e`
démarre le service compose `backend-e2e` (profil `e2e`, http://localhost:8001), une API
sur sa propre base `smartstock_e2e` et ses propres bases Redis. Au premier lancement,
`prepare_e2e_database` crée cette base, la migre, crée les comptes de démonstration
(`DEMO_PASSWORD` du `.env`) et trois produits avec 26 semaines de ventes
(`create_e2e_history`), pour que les prévisions aient un historique. Le serveur Next.js des tests écoute sur le port 3300 (le
`next dev` du port 3000 reste branché sur la base de développement). Arrêter l'API de
test : `docker compose --profile e2e stop backend-e2e`. Captures 1280×720 des pages :
`SCREENSHOTS=1 npm run test:e2e -- screenshots` (dans `test-results/screenshots/`). Les captures de `/design`
sont écrites dans `docs/screenshots/design/`.

Tout le dépôt : `pre-commit run --all-files`.

La CI GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) exécute les
mêmes vérifications, vérifie que `docs/api/openapi.yaml` et les types générés sont à jour,
puis lance Playwright contre une API Django démarrée dans le job (suite complète sur
Chromium, suite smoke sur Firefox et WebKit).

---

## Structure du projet

```
smartstock/
├── backend/                  # API Django REST
│   ├── config/               # settings (base, dev, test, prod), urls, celery, wsgi / asgi
│   ├── apps/                 # core, accounts, catalog, inventory, analytics, dashboard, reports
│   ├── requirements/         # base.txt, dev.txt (versions épinglées)
│   └── pyproject.toml        # ruff, pyright, pytest, coverage
├── frontend/                 # Next.js
│   ├── src/app/              # pages (App Router), layout, providers
│   ├── src/lib/              # format.ts (fr-FR, MRU, Africa/Nouakchott), api/schema.d.ts
│   └── e2e/                  # tests Playwright
├── docs/                     # cahier des charges, UML, base de données, API, architecture
├── docker-compose.yml
├── .env.example              # toutes les variables, avec des valeurs d'exemple
└── .github/workflows/ci.yml
```

---

## Documentation

| Document | Contenu |
|---|---|
| [Cahier des charges](docs/cahier-des-charges.md) | Besoins fonctionnels et non fonctionnels |
| [Matrice de traçabilité](docs/requirements-traceability.md) | Chaque exigence → entité, endpoint, page, tests |
| [Cas d'utilisation](docs/uml/use-cases.md), [diagramme de classes](docs/uml/class-diagram.md), [séquences](docs/uml/sequences.md) | Conception UML |
| [Modèle de données](docs/database/erd.md) | ERD, tables, contraintes |
| [Endpoints de l'API](docs/api/endpoints.md) | Spécification de l'API REST |
| [Architecture technique](docs/technical/architecture.md) | Composants, sécurité, décisions |
