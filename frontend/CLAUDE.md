# SmartStock frontend — CLAUDE.md

Next.js web app for SmartStock. Read the root `CLAUDE.md` first (product mindset,
definition of done, Git rules). This file covers frontend rules only.

---

## Stack

| Purpose          | Library                                                          |
|------------------|------------------------------------------------------------------|
| Framework        | Next.js 16 (App Router), React, TypeScript `strict`              |
| Runtime          | Node.js LTS (≥ 20.9, required by Next.js 16)                     |
| Styling / UI     | Tailwind CSS, shadcn/ui (Radix), lucide-react icons, next-themes |
| Data fetching    | TanStack Query                                                   |
| Tables           | TanStack Table                                                   |
| Forms            | React Hook Form + Zod (`@hookform/resolvers`)                    |
| Charts           | Chart.js via react-chartjs-2 (spec §8)                           |
| API types        | openapi-typescript + openapi-fetch, generated from the Django schema |
| Dates            | date-fns with the `fr` locale                                    |
| Toasts / command | sonner, shadcn `Command` (cmdk) for the ⌘K palette               |
| Tests            | Vitest + Testing Library + MSW; Playwright for E2E; `@axe-core/playwright` (accessibility) |
| Quality          | ESLint, Prettier (+ prettier-plugin-tailwindcss)                 |

Scripts in `package.json`: `dev`, `build`, `start` (standalone server), `lint`, `format`,
`format:check`, `typecheck` (`next typegen && tsc --noEmit`), `test`, `test:e2e`,
`test:design` (axe, keyboard and screenshots of the dev-only `/design` page),
`gen:api` (reads `../docs/api/openapi.yaml` and writes `src/lib/api/schema.d.ts`, which is
committed; CI fails if it is out of date).

Use Context7 for current Next.js 16 conventions: route protection lives in
`src/proxy.ts` (not `middleware.ts`).

---

The API contract is `docs/api/endpoints.md` (types generated from the OpenAPI schema);
the tests each page needs are in `docs/requirements-traceability.md`.

---

## Layout

```
frontend/
├── src/
│   ├── app/
│   │   ├── (auth)/connexion/page.tsx
│   │   ├── (app)/layout.tsx              # sidebar + header, needs a session
│   │   ├── (app)/tableau-de-bord/...
│   │   ├── (app)/...                     # one folder per page (see "Pages")
│   │   ├── api/auth/login/route.ts       # BFF: calls Django, sets httpOnly cookies
│   │   ├── api/auth/logout/route.ts
│   │   ├── api/auth/refresh/route.ts
│   │   └── api/backend/[...path]/route.ts # BFF proxy to Django, adds the JWT
│   ├── proxy.ts                          # redirects to /connexion without a session
│   ├── components/
│   │   ├── ui/                           # shadcn components (generated, lightly themed)
│   │   ├── layout/                       # sidebar, header, page-header, breadcrumbs
│   │   ├── data-table/                   # reusable table, toolbar, pagination, filters
│   │   └── charts/                       # chart wrappers with the shared theme
│   ├── features/<domain>/                # products, movements, analytics, ...
│   │                                     # components, hooks, Zod schemas, columns
│   ├── lib/
│   │   ├── api/                          # client, generated schema.d.ts, query keys
│   │   ├── auth/                         # session helpers, role checks
│   │   └── format.ts                     # fr-FR numbers, MRU currency, dates
│   └── styles/globals.css                # design tokens (CSS variables)
├── e2e/                                  # Playwright tests
├── Dockerfile                            # multi-stage, `output: "standalone"`
└── package.json
```

---

## Auth (BFF pattern)

- `POST /api/auth/login` (Next route handler) calls Django `auth/login/`, stores access
  and refresh tokens in **httpOnly, Secure, SameSite=Lax** cookies, returns the user.
- Every browser request goes to `/api/backend/*`; the proxy route adds
  `Authorization: Bearer <access>` and forwards to Django. On 401 it refreshes once,
  retries, and if refresh fails it clears the cookies (→ redirect to `/connexion`).
- Server components that need data call Django directly with the token from the cookie.
- Tokens are never readable by client JavaScript and never stored in localStorage.
- `proxy.ts` redirects unauthenticated users to `/connexion?next=...`. Admin-only routes
  redirect a gestionnaire to the dashboard with a toast. Real enforcement is the API.

---

## Data fetching and forms

- TanStack Query for all client data: one query-key factory per domain
  (`productKeys.list(filters)`, `productKeys.detail(id)`), sensible `staleTime`.
- Mutations invalidate exactly the related queries (recording a movement invalidates
  the product, its movements, alerts, dashboard summary and notifications).
- No optimistic updates on stock quantities — wait for the server.
- Table state (page, page size, sort, filters, search) lives in the URL search params,
  so views can be bookmarked and shared; it maps 1:1 to DRF query params.
- Polling: notifications every 60 s; an analytics run's status every 2 s while it is
  queued or running.
- Forms: React Hook Form + Zod; the Zod schema mirrors the API rules; DRF field errors
  from the standard error format are mapped onto the matching fields; the submit button
  shows a pending state and is disabled while submitting.
- The stock exit form shows the available quantity live and blocks a value above it
  (the API still checks).

---

## Design system — must look professional, never AI-generated

Reference feel: professional B2B tools such as Linear, Stripe Dashboard, Vercel
dashboard — calm, dense, precise, trustworthy. The values below are **decisions, not
suggestions**: use exactly these so every page looks like the same product.

**Never**: gradients, glassmorphism, glows, neon, emoji in the UI, decorative
illustrations, AI-generated images, big hero banners, "Bienvenue ! 👋" filler cards, a
random icon on every card title, rainbow charts, heavy shadows, everything wrapped in
cards, centered marketing layouts, fake testimonials, fake numbers, links or buttons that
lead nowhere (e.g. no "Mot de passe oublié ?" link without a real flow — write
« Mot de passe oublié ? Contactez votre administrateur. » instead).

### Tokens (defined once as CSS variables in `globals.css`, used through Tailwind)

| Token | Light | Dark |
|-------|-------|------|
| App background | zinc-50 `#fafafa` | zinc-950 `#09090b` |
| Surface (cards, tables, sidebar) | white | zinc-900 `#18181b` |
| Border | zinc-200 `#e4e4e7` | zinc-800 `#27272a` |
| Text | zinc-900 `#18181b` | zinc-50 `#fafafa` |
| Muted text | zinc-500 `#71717a` | zinc-400 `#a1a1aa` |
| Accent (primary button, active nav, focus ring, main chart series) | teal-700 `#0f766e`, hover teal-800 | teal-400 `#2dd4bf` with zinc-950 text |
| Success / OK | emerald-600 | emerald-400 |
| Warning / stock faible | amber-600 | amber-400 |
| Danger / rupture / risque élevé | red-600 | red-400 |
| Info | sky-600 | sky-400 |

- Status badges: subtle style — light `bg-{color}-50 text-{color}-700 ring-1 ring-inset
  ring-{color}-600/20`, dark `bg-{color}-500/10 text-{color}-400 ring-{color}-500/20`.
  One mapping everywhere: En stock = emerald, Stock faible = amber, Rupture = red,
  Risque élevé / moyen / faible = red / amber / zinc, Priorité haute / moyenne / basse =
  red / amber / zinc, ABC/XYZ classes = neutral zinc badge with mono text (`AX`),
  commande En attente / Partiellement reçue / Reçue / Annulée = sky / amber / emerald /
  zinc.
- Charts: main series teal-600, comparison / baseline zinc-400, actual values zinc-900
  (zinc-100 in dark), forecast teal-600 dashed, 80 % interval teal-600 at 12 % opacity,
  seuil minimal amber-500 dashed line, point de commande teal-600 dotted line.

**Typography**: Geist Sans via `next/font` for everything; Geist Mono for codes and
references (`PRD-00123`, `CMD-2026-0042`).
Page title `text-2xl font-semibold tracking-tight` (24 px) · section title `text-base
font-semibold` (16 px) · body `text-sm` (14 px) · table cells 13 px · labels and badges
`text-xs` (12 px) · KPI values `text-2xl font-semibold`. Every number uses `tabular-nums`.

**Sizes and spacing** (8 px grid):
- Sidebar 240 px (collapsed 56 px), top bar 56 px, content max width 1400 px,
  page padding 24 px (16 px on mobile), gaps 16 px / 24 px, card padding 20 px.
- Buttons and inputs 36 px high, table rows 40 px, radius 8 px for cards / dialogs and
  6 px for buttons / inputs / badges.
- 1 px borders instead of shadows; `shadow-sm` only on dropdowns, popovers and dialogs.
- lucide icons 16 px (stroke 1.75) in buttons and tables, 18 px in the sidebar. Icons only
  where they help scanning (navigation, action buttons, status).
- Motion: 150 ms ease-out for hover / press, 200 ms for dialogs and sheets, nothing that
  bounces; respect `prefers-reduced-motion`.

**Brand**: name « SmartStock ». Wordmark = a simple geometric mark drawn as an SVG
component (three stacked rounded bars in the accent color) + "SmartStock" in Geist
semibold. Favicon from the same mark. Browser titles like « Produits · SmartStock ».

### Formatting (fr-FR)
Numbers `12 345`, money `12 345,50 MRU` (currency from SystemSettings) with
`Intl.NumberFormat`, dates and times shown in the `Africa/Nouakchott` time zone
(`settings/public/`), dates `21/12/2026`, date-time `21/12/2026 14:05`, relative times
« il y a 2 h ». Never show raw values like `12.3333333` or ISO dates.

### States and feedback
- Every data view has a loading skeleton **the same size as the final content** (no layout
  shift), an empty state (one sentence + the action that fixes it, e.g. « Aucun mouvement
  pour cette période »), and an error state with « Réessayer ».
- Toast for the success or failure of every mutation; confirmation dialog for destructive
  or irreversible actions (archive, cancel an order, adjustment).
- Designed 404, 403 and 500 pages in the same style, with a way back.

### Copy
Short, precise, professional French. Buttons are verbs: « Enregistrer la sortie »,
« Créer la commande », « Marquer comme justifiée ». No marketing tone, no exclamation
marks. Every technical term has a tooltip in plain French (« Point de commande »,
« Stock de sécurité », « Classe AX », « WAPE »).

### Accessibility
Labels on every input, visible focus ring, keyboard navigation in menus, tables and the
command palette, WCAG AA contrast in both themes, `aria-label` on icon-only buttons.

---

## Screen blueprints — what the user sees

**App shell**
- Sidebar: wordmark at top; groups « Pilotage » (Tableau de bord, Rapports),
  « Stock » (Produits, Catégories, Mouvements, Alertes), « Achats » (Fournisseurs,
  Commandes, Réapprovisionnement), « Intelligence » (Prévisions, Anomalies,
  Classification ABC/XYZ, Analyses), « Administration » (Utilisateurs, Paramètres,
  Journal — admin only); open-alert count badge next to « Alertes »; user name and role at
  the bottom. Active item: accent text + subtle accent background.
- Top bar: search trigger « Rechercher… ⌘K » (products, pages, actions such as
  « Enregistrer une sortie »), notifications bell with count and a popover list, theme
  toggle, user menu (Mon compte, Se déconnecter).
- Page header: breadcrumbs, title, one-line description, primary action on the right
  (one primary button per view).

**Connexion**: centered 400 px card on the app background — wordmark, « Connexion »,
email, password with show/hide, inline error « Email ou mot de passe incorrect », full-width
« Se connecter » with pending state, the "mot de passe oublié" sentence above. Nothing else.

**Tableau de bord**
1. Header: « Tableau de bord », « Situation au 22/12/2026 à 14:05 », period selector
   (7 j · 30 j · 90 j · 12 mois), « Exporter ».
2. Six KPI tiles: Produits actifs · Catégories · Fournisseurs · Valeur du stock ·
   En rupture (red value when > 0) · Stock faible (amber value when > 0). Each: label
   12 px muted, value 24 px, one secondary line (« +3 ce mois », « sur 60 produits »).
   Rupture and stock faible tiles open the filtered product list.
3. « Mouvements de stock » chart (entrées vs sorties per day or week) on 2/3 of the width;
   « À traiter » panel on 1/3: Commandes à passer (high-priority recommendations),
   Alertes ouvertes, Anomalies à risque élevé — 5 items each, « Voir tout ».
4. « Produits les plus demandés » and « Produits les moins demandés » (compact tables
   with quantity and a small trend line); « Dernières opérations » (time, type badge,
   product, quantity, user).
5. « Prévisions — 4 prochaines semaines »: expected demand vs the last 4 weeks, accuracy
   of the last run, products at risk of running out before their next delivery.
6. Footer line: « Analyses mises à jour le 22/12/2026 à 02:00 » → link to /analyses.

**List pages (products, movements, orders, suppliers…)**: header with count
(« 60 produits ») and primary action; toolbar on one row — search (280 px) and filter
popovers on the left, export and column visibility on the right; when the toolbar is
narrow the filters collapse into one « Filtres » button; active filters shown as
removable chips with « Réinitialiser »; table; footer « 1–25 sur 60 » + page size.
Columns marked `priority: "low"` are hidden below 1366 px (still available in
« Colonnes »); the actions column is pinned on the right (`pin: "right"`) with an edge
when the table scrolls sideways. Product columns: Référence (mono) · Produit (name,
category muted below) · Fournisseur (low) · État (stock status badge) · Stock
(right-aligned, « seuil 25 » muted below) · Prix unitaire · Valeur (low) · Classe ·
Couverture (jours) · actions menu.

**Product detail**: header with name, reference, status badge, category; actions
« Enregistrer une entrée », « Enregistrer une sortie » (primary), menu (Modifier,
Archiver). Tabs: Vue d'ensemble · Mouvements · Prévisions · Réapprovisionnement ·
Anomalies. Overview: 4 tiles (Stock actuel, Valeur, Couverture estimée, Classe ABC/XYZ
with tooltip), « Niveau de stock » chart over 6 months with the seuil minimal and point de
commande lines, an « Informations » card and a « Recommandation » card with its action.

**Forms**: product / supplier / user forms on their own page, in titled sections, two
columns on desktop, helper text under non-obvious fields, sticky footer « Annuler » /
« Enregistrer ». Stock movements in a side sheet that can be opened from anywhere
(header button, product page, ⌘K): segmented control Entrée / Sortie / Ajustement,
product combobox showing current stock, quantity with live « Disponible : 42 » and
« Stock après opération : 30 », reason (sortie), supplier (entrée), date-time (default
now, at most 7 days in the past, never in the future), comment (required for an
ajustement, which both roles can record, with a confirmation dialog).

**Réapprovisionnement**: summary bar (orders to place, total estimated cost, budget
progress bar if a budget is set); table with a selection checkbox per row, priority badge,
product, supplier, stock / position, couverture bar (days of cover vs lead time), suggested
quantity, suggested date, cost, row menu « Ignorer ». Primary action « Créer les
commandes » (enabled when rows are selected) opens a review dialog **grouped by
supplier** (editable quantity and unit cost per line, total per order); confirming creates
one order per supplier with one line per recommendation, then a toast lists the order
numbers with links. Row → side sheet: the French rationale, the values
used (demande moyenne, délai, stock de sécurité, point de commande, EOQ) with tooltips,
and the simulation chart (recommended policy vs current threshold) with its numbers
(jours de rupture, taux de service, coût).

**Commandes**: list with number (mono), supplier, status badge, lines count, received /
ordered quantity, total, expected date (overdue in red), filters status / supplier /
product / overdue. Detail: header with number, supplier, status, actions « Réceptionner »
(primary), « Modifier » (only while En attente), « Annuler la commande » (confirmation
dialog, reason required); lines table (product, ordered, received, remaining, unit cost,
total, recommendation link); receptions history. « Réceptionner » opens a side sheet with
one quantity input per line, prefilled with the remaining quantity, and the reception
date. New order form: supplier first, then lines limited to that supplier's products.

**Prévisions (product)**: chart with history (solid), forecast (dashed), 80 % band,
actual values over past forecasts; side panel « Modèle retenu » with the reason in plain
French (« Croston/SBA : demande intermittente »), metrics with tooltips, table comparing
all candidate models.

**Anomalies**: tabs by status (Nouvelles · Confirmées · Justifiées · Fausses alertes),
risk filter; table with date, product, type, user, risk badge + score bar. Detail: one
sentence saying what happened, contributing factors, the movement, a small chart of the
product's recent movements with the anomaly highlighted, review form (status + comment).

**Classification ABC/XYZ**: 3×3 matrix (rows A/B/C, columns X/Y/Z), each cell with
product count and share of value, accent intensity by share; clicking a cell filters the
table below; Pareto chart (value per product + cumulative line with 80 % / 95 % guides);
side panel with the advice for the selected cell.

**Rapports**: one card per report (title, description, period picker, « Aperçu »,
« PDF », « Excel »); the preview shows the same table that goes into the file.

---

## Visual quality process

1. **Design system before features.** Phase 4 starts with the tokens, themed shadcn
   components, the app shell and a development-only `/design` page that shows colors,
   typography, buttons, inputs, badges, a table, empty / loading / error states and
   example charts in light and dark. Send me its screenshots and wait for my approval
   before building feature pages.
2. **Every page, before it is done** (per feature): one Playwright screenshot at 1280×720
   in light mode — the real viewport (1920×1080 at 150 %, projectors are similar). Check
   that nothing is broken: no horizontal overflow, no cut-off content (a pinned column
   covering another, a clipped toolbar), no console errors. Every layout must work at
   1280 px. Polish ideas go to `docs/design-backlog.md`, not into the feature.
3. **Full visual review, once in Phase 8**: Playwright screenshots of every page at
   1280×720, 1366×768, 1440×900 and 390×844, light and dark, saved in
   `docs/screenshots/<page>/` (reused in the user guide). Look at them and check:
   - aligned to the 8 px grid, consistent heights, nothing touching the edges
   - one primary button per view
   - numbers right-aligned, `tabular-nums`, fr-FR format
   - long names truncated with a tooltip; nothing overflows at 390 px
   - no English or untranslated text; French accents correct (é, è, à, ç)
   - no layout shift while loading; empty and error states designed
   - only token colors; status colors follow the mapping
   Fix what fails and work through `docs/design-backlog.md`, then take the screenshots
   again.
4. **Visual regression (Phase 8)**: Playwright `toHaveScreenshot()` on the main pages with
   seeded data; baselines are created once the polish pass is done and updated only on
   purpose.
5. **Feels fast**: the dashboard's first data is rendered on the server; no page that is
   only a spinner; links prefetched; the dashboard shows data in under 1 s with the demo
   data.

Use the frontend-design skill when designing a new page, within these rules.

---

## Pages (French routes) — everything in the cahier

| Route | Content (spec section) | Roles |
|-------|------------------------|-------|
| `/connexion` | Login, error messages, redirect to `next` (§5.1) | public |
| `/tableau-de-bord` | KPIs: products, categories, suppliers, stock value, ruptures, stock faible; latest operations; movements chart with period selector; most / least requested products; summary of forecasts, recommendations to act on, open alerts and high-risk anomalies (§5.7) | all |
| `/produits` | Table with search (name / reference), filters (category, supplier, stock status, ABC/XYZ, archived), export (§5.2) | all |
| `/produits/nouveau`, `/produits/[id]/modifier` | Product form (§5.2) | admin |
| `/produits/[id]` | Product detail: info, stock status, movement history, forecast chart vs actual, ABC/XYZ class and history, current recommendation with "Créer la commande", related anomalies, quick actions (entry / exit) | all |
| `/categories` | List + form + products of a category (§5.3) | admin edits, all view |
| `/fournisseurs`, `/fournisseurs/[id]` | List, form, products supplied, supply history, measured lead time (§5.4) | admin edits, all view |
| `/mouvements` | History with filters by period, type, reason, product, user (§5.5, §5.8) | all |
| `/mouvements/nouveau` | Entry / exit / adjustment form with live availability (§5.5) | all |
| `/commandes`, `/commandes/nouveau`, `/commandes/[id]` | Purchase orders with several lines (one supplier per order): pending / partially received / received / cancelled; create, edit while pending, receive with a quantity per line (partial), cancel (§5.5, §6.2) | all |
| `/alertes` | Open alerts + history, link to the product and to "Créer la commande" (§5.6) | all |
| `/previsions`, `/previsions/[productId]` | Forecast overview (accuracy per product, chosen model) and per-product chart with interval, forecast vs actual, metrics, explanation (§6.1) | all |
| `/reapprovisionnement` | Recommendations sorted by priority: suggested quantity, date, cost, rationale; budget view; simulation results; select recommendations → « Créer les commandes » (one order per supplier); dismiss (§6.2) | all |
| `/anomalies`, `/anomalies/[id]` | List by risk level and status; detail with the movement, the product's recent movements, contributing factors, review form (§6.3) | all |
| `/classification` | ABC/XYZ 3×3 matrix (click a cell → products), Pareto chart, table, advice per class, class changes (§6.4) | all |
| `/rapports` | Stock state, product performance, movement history; period filters; download PDF / Excel (§5.8) | all |
| `/analyses` | Analytics runs history and status, trigger a run (one module or all) | admin triggers, all view |
| `/utilisateurs` | Users: create, edit role, deactivate (§5.1) | admin |
| `/parametres` | SystemSettings form, grouped by module, with explanations | admin |
| `/journal` | Audit log with filters (actor, action, date) | admin |
| `/compte` | Edit own profile, change password (§5.1) | all |

---

## Testing

- Vitest + Testing Library + MSW for components and hooks with logic (forms, tables,
  formatting helpers, role-based navigation).
- Playwright E2E against the real backend with seeded data:
  log in as admin and as gestionnaire; gestionnaire cannot reach admin pages;
  create a product; record an entry; an exit larger than stock is refused with a clear
  message; receive a two-line purchase order partially then completely; trigger an
  analytics run and see results; review an anomaly; select recommendations and create
  the orders (one per supplier); download a PDF and an Excel report. Each test checks
  there are no console errors.
- Browsers: the full E2E suite runs on **Chromium**; a smoke suite (`e2e/smoke.spec.ts`:
  login, dashboard, record a movement, download one report) also runs on **Firefox** and
  **WebKit** (Playwright projects).
- Accessibility: `e2e/a11y.spec.ts` runs `@axe-core/playwright` on every main page, light
  and dark, as admin; no WCAG 2.1 AA violation is allowed.
- `npm run lint`, `npm run typecheck`, `npm run test` pass before every commit.
