# Design backlog — polish pass (Phase 8)

Features are built first; visual polish is done once, in Phase 8, together with the full
visual review (1280, 1366, 1440 and 390 px, light and dark) and the visual regression
baselines (see "Visual quality process" in `frontend/CLAUDE.md`).

During Phases 4–7, add an item here instead of polishing inside a feature. Structural
problems (overflow, cut-off content, broken layout at 1280 px, console errors) are not
polish: fix them in the feature.

Each item: what to change, where, and why it matters to the user.

## App shell

- [ ] **Shortcut label by platform** — the search trigger shows « ⌘K »; show « Ctrl K » on
  Windows and Linux, « ⌘K » on macOS (`components/layout/app-shell.tsx`, also the hint in
  the command palette). Most users and the projector machine run Windows. Reminder: this
  is still to do — Windows must show « Ctrl K ».
- [x] **Bell and sidebar counts agree** — in the real app the bell count and the sidebar
  « Alertes » badge must be consistent: the bell may count open alerts + anomalies, but
  never fewer than the open alerts the sidebar shows
  (`components/layout/notifications-bell.tsx`, `components/layout/sidebar.tsx`). Two
  different numbers for the same thing make the user doubt both. *Done in Phase 7 D:
  both read the same `notifications/summary/`; the bell shows open alerts + new high-risk
  anomalies and spells out both counts in its popover.*
- [ ] **Sidebar end above the user card** — at 1280×720 the last navigation items scroll
  behind the user card; add a clear separation (border) or a fade above the card so items
  never look cut off under it (`components/layout/sidebar.tsx`).
- [ ] **Sidebar scrolling and spacing** — at 1280×650 the navigation is taller than the
  window: use the shadcn `ScrollArea` for a thin scrollbar and tighten the item and group
  spacing so more of the menu fits (`components/layout/sidebar.tsx`). Keep 36 px targets.
- [ ] **Smaller bell badge** — the unread count on the notifications bell is too heavy
  for the 36 px icon button; make it smaller and keep it legible
  (`components/layout/notifications-bell.tsx`).

## Charts

- [ ] **Legend markers match the series** — line series should show a line / point
  marker, bars a square; today every legend item is the same rounded square
  (`components/charts/theme.ts`, per-chart `pointStyle`).
- [ ] **Visible « Intervalle 80 % » swatch** — the 12 % teal swatch almost disappears in
  the legend; give it a teal border or a stronger fill in the legend only
  (`components/charts/forecast-chart.tsx`).
- [ ] **One « Demande réelle » series** — merge « Demande observée » (history line) and
  « Réel » (points over the forecast period) into a single series named « Demande
  réelle », so the legend tells one story: what was sold vs what was forecast
  (`components/charts/forecast-chart.tsx`, its summary text and the tooltips).

## Checks

- [ ] **`/design/exemple` opens in dev** — confirm the full-page example still opens with
  `npm run dev` (direct URL and the link from `/design`), in both themes.

## Catalogue

- [ ] **Phone numbers grouped everywhere** — the supplier pages show « +222 45 25 77 10 »
  (`formatPhone`); use it in the users table and on the account page too, so a number
  reads the same on every screen.

## Mouvements et alertes

- [ ] **One primary button on /mouvements** — the top bar's « Nouveau mouvement » and the
  page header's open the same sheet, both plum: keep one primary per view (e.g. hide the
  page button on this route, or make it outline) (`features/movements/movements-view.tsx`).
- [ ] **Bell badge size** — the count pill on the bell is small at 1280 px; consider the
  same size as the sidebar « Alertes » badge (`components/layout/notifications-bell.tsx`).
- [ ] **Relative times around one day** — /alertes shows « il y a 24 heures » for one row
  and « hier » for the next; switch to « hier » from 22 h or by calendar day
  (`lib/format.ts`, `formatRelative`).
- [ ] **Long product names in the page title** — « Dattes Deglet Nour, carton de … » is cut
  at 1280 px; a smaller title size or a second line for long names would show it whole
  (`components/page-header.tsx`).
- [ ] **One primary button on /tableau-de-bord** — the top bar's « Nouveau mouvement » and the
  header's « Enregistrer une sortie » are both plum, as on /mouvements: decide once for both
  pages (`features/dashboard/dashboard-view.tsx`).
- [ ] **Dashboard chart on closed days** — days without any movement (Fridays, holidays) leave
  gaps in the 30-day chart; consider hiding closed days from the x axis
  (`components/charts/movements-chart.tsx`).
- [ ] **Report period next to its chip** — on /rapports the selected period is written as text
  after the « Période » chip; consider showing the dates in the chip itself on every page
  (`components/data-table/period-filter.tsx`).
- [ ] **Report preview on narrow screens** — the main preview table scrolls sideways inside its
  box at 1280 px for the movement history (10 columns); review column widths in the Phase 8
  pass (`features/reports/report-preview.tsx`).
- [ ] **Journal row click** — open the entry sheet by clicking anywhere on the row, not only on
  « Détails » (`components/data-table/data-table.tsx` has no row action yet).
- [ ] **Non-breaking spaces in analytics sentences** — « (CV ≤ 0,50) » can wrap after « ≤ » in
  the run sheet and the « Lecture de la matrice » panel; use U+00A0 around the comparison
  signs in `services/abc_xyz.py` explanations.
- [ ] **Command-line runs** — a run launched by `run_all_analytics` (the seed) shows
  « Planifiée » like the nightly run; consider « Ligne de commande » if the API exposes the
  origin.
- [ ] **Matrix cell hover** — an empty cell (0 produit) looks clickable like the others;
  consider a lighter look for empty cells (`features/analytics/classification-view.tsx`).
- [ ] **French punctuation in API sentences** — the « Modèle retenu » reason now uses U+00A0
  before « : » and « ; »; the other API sentences (disclaimer, dashboard explanation, risk
  sentences, ABC/XYZ advice) still use a normal space and can wrap before the sign.
- [ ] **Forecast chart range** — with 52 weeks of history the 4 forecast weeks take a small
  part of the chart; consider a « 13 sem. · 26 sem. · 1 an » segment (`history_weeks` exists
  in the API) on `/previsions/[id]`.
- [ ] **Forecast table sorting by accuracy** — the API sorts by `wape`; the « Précision »
  column could sort through it (ascending error = descending accuracy).
- [ ] **Intermittent E2E check** — `movements.spec.ts › accessibilité (dark)` once read an
  empty `<title>` (axe `document-title`) right after the movement sheet closed, under the
  2-worker full run; passes alone. Wait for the title before `expectAccessible` (Phase 8).
- [ ] **Réapprovisionnement: simulation chart period** — six months of daily steps are dense
  in the 576 px sheet; consider a « 1 mois · 3 mois · 6 mois » segment or a zoom on the last
  weeks (`components/charts/simulation-chart.tsx`).
- [ ] **Réapprovisionnement: cover bar scale** — the scale is `2 × délai + 7 j`, so every low
  priority product shows a full bar; a log-like scale or a « > 30 j » cap would tell them
  apart (`features/replenishment/labels.tsx`).
- [ ] **Review dialog with many suppliers** — with 6+ suppliers selected the dialog scrolls a
  long way; consider collapsing each supplier block to its total.
- [ ] **Sidebar spacing** — item gap went from 12 to 8 px so « Réapprovisionnement » and
  « Classification ABC/XYZ » fit next to the Windows scrollbar; check the rhythm against the
  reference at 1366 and 1440 px.
- [ ] **Recommendation history** — ordered / dismissed recommendations are reached through the
  « État » filter only; a « Historique » tab like /alertes may be clearer.
