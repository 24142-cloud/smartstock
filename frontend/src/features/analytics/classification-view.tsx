"use client";

import type { ColumnDef } from "@tanstack/react-table";
import { ArrowRight, Grid3x3, X } from "lucide-react";
import Link from "next/link";
import { useMemo } from "react";

import { ParetoChart } from "@/components/charts/pareto-chart";
import { DataTableColumnHeader } from "@/components/data-table/column-header";
import { DataTable } from "@/components/data-table/data-table";
import { DataTableFacetedFilter } from "@/components/data-table/faceted-filter";
import { DataTableToolbar, type FilterChip } from "@/components/data-table/toolbar";
import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/states/empty-state";
import { ErrorState } from "@/components/states/error-state";
import { ClassBadge, StatusBadge } from "@/components/status-badge";
import { Term } from "@/components/term";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useTableUrlState } from "@/hooks/use-table-url-state";
import { useSession } from "@/lib/auth/session";
import {
  countLabel,
  EMPTY,
  formatDate,
  formatDateTime,
  formatNumber,
  formatPercent,
  formatRatio,
  formatWholeCurrency,
} from "@/lib/format";
import { cn } from "@/lib/utils";

import {
  useClassificationMatrix,
  useClassifications,
  usePareto,
  type Classification,
  type ClassificationMatrix,
  type MatrixCell,
} from "./api";
import {
  ABC_CLASSES,
  ABC_MEANING,
  ABC_OPTIONS,
  cellMeaning,
  ClassCell,
  XYZ_CLASSES,
  XYZ_MEANING,
  XYZ_OPTIONS,
} from "./classes";

/** Table columns → the API's `ordering` fields. */
const SORTABLE: Record<string, string> = {
  name: "name",
  value: "consumption_value",
  cv: "cv",
};
const CELLS = ABC_CLASSES.flatMap((abc) => XYZ_CLASSES.map((xyz) => `${abc}${xyz}`));
const PROFILE_OPTIONS = [
  { value: "SMOOTH", label: "Régulière" },
  { value: "ERRATIC", label: "Erratique" },
  { value: "INTERMITTENT", label: "Intermittente" },
  { value: "LUMPY", label: "Sporadique" },
  { value: "NO_DEMAND", label: "Aucune demande" },
];
const CV_EXPLANATION =
  "Coefficient de variation : écart type de la demande mensuelle divisé par sa moyenne. Plus il est élevé, moins la demande est régulière.";
const PROFILE_EXPLANATION =
  "D'après la demande hebdomadaire : régulière, erratique (quantités variables), intermittente (semaines sans demande) ou sporadique (les deux).";

/** Background of a matrix cell: the lavender accent, stronger for a larger share of value. */
function cellBackground(share: number): string {
  const strength = Math.round(6 + Math.min(Math.max(share, 0), 1) * 60);
  return `color-mix(in oklab, var(--lavender) ${Math.min(strength, 40)}%, var(--card))`;
}

// ─── Matrix ───────────────────────────────────────────────────────────

function MatrixCellButton({
  cell,
  selected,
  onSelect,
}: {
  cell: MatrixCell;
  selected: boolean;
  onSelect: () => void;
}) {
  const key = `${cell.abc_class}${cell.xyz_class}`;
  const share = Number(cell.value_share);
  const figures = `${cell.product_count > 1 ? "produits" : "produit"} · ${formatPercent(share)} de la valeur`;
  const meaning = cellMeaning(cell.abc_class, cell.xyz_class).replace(/^Classe \w+ : /, "");
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={onSelect}
      style={{ backgroundColor: cellBackground(share) }}
      className={cn(
        "flex min-h-24 flex-col items-start justify-between gap-2 rounded-lg p-3 text-left transition-shadow outline-none focus-visible:ring-2 focus-visible:ring-ring",
        "hover:shadow-raised",
        selected && "ring-2 ring-primary",
      )}
    >
      <span className="flex w-full flex-wrap items-center justify-between gap-1.5">
        {/* Space text nodes between the parts: the name is built from the DOM. */}
        <span>
          <span className="sr-only">Classe</span>{" "}
          {/* On the card color in both themes: its tint over a strong cell is too faint. */}
          <ClassBadge value={key} className="bg-card dark:bg-card" />
        </span>{" "}
        {cell.needs_attention ? <StatusBadge tone="warning">À surveiller</StatusBadge> : null}
      </span>{" "}
      <span className="leading-tight">
        <span data-numeric className="block text-headline font-bold tabular-nums">
          {formatNumber(cell.product_count)}
        </span>{" "}
        <span className="block text-xs text-foreground/80 tabular-nums">{figures}</span>
      </span>{" "}
      <span className="sr-only">{`${meaning.charAt(0).toUpperCase()}${meaning.slice(1)}`}</span>
    </button>
  );
}

function MatrixCard({
  matrix,
  selected,
  onSelect,
}: {
  matrix: ClassificationMatrix;
  selected: string | null;
  onSelect: (cell: string | null) => void;
}) {
  const cells = new Map(matrix.cells.map((cell) => [`${cell.abc_class}${cell.xyz_class}`, cell]));
  return (
    <Card className="lg:col-span-2">
      <CardHeader>
        <CardTitle>
          <h2>Matrice ABC/XYZ</h2>
        </CardTitle>
        <CardDescription>
          Lignes : valeur consommée (A forte, C faible). Colonnes : régularité de la demande (X
          régulière, Z irrégulière). Cliquez une cellule pour filtrer les produits.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div
          role="group"
          aria-label="Matrice ABC/XYZ"
          className="grid grid-cols-[minmax(7rem,auto)_repeat(3,minmax(0,1fr))] gap-2"
        >
          <span />
          {XYZ_CLASSES.map((xyz) => (
            <p key={xyz} className="px-1 pb-1 text-xs leading-tight text-muted-foreground">
              <span className="block text-sm font-semibold text-foreground">Classe {xyz}</span>
              {XYZ_MEANING[xyz]}
            </p>
          ))}
          {ABC_CLASSES.map((abc) => (
            <div key={abc} className="contents">
              <p className="flex flex-col justify-center pr-2 text-xs leading-tight text-muted-foreground">
                <span className="block text-sm font-semibold text-foreground">Classe {abc}</span>
                {ABC_MEANING[abc]}
              </p>
              {XYZ_CLASSES.map((xyz) => {
                const key = `${abc}${xyz}`;
                const cell = cells.get(key);
                return cell ? (
                  <MatrixCellButton
                    key={key}
                    cell={cell}
                    selected={selected === key}
                    onSelect={() => onSelect(selected === key ? null : key)}
                  />
                ) : null;
              })}
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

function AdvicePanel({
  matrix,
  selected,
  onClear,
}: {
  matrix: ClassificationMatrix;
  selected: string | null;
  onClear: () => void;
}) {
  const cell = matrix.cells.find((item) => `${item.abc_class}${item.xyz_class}` === selected);
  if (!cell) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>
            <h2>Lecture de la matrice</h2>
          </CardTitle>
          <CardDescription>
            {countLabel(matrix.product_count, "produit")} classés, valeur consommée{" "}
            {formatWholeCurrency(matrix.total_value)}.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ul className="space-y-2 text-sm">
            {matrix.explanations.map((line) => (
              <li key={line} className="leading-snug">
                {line}
              </li>
            ))}
          </ul>
          <p className="mt-4 text-xs text-muted-foreground">
            Sélectionnez une cellule pour afficher le conseil de gestion correspondant.
          </p>
        </CardContent>
      </Card>
    );
  }
  const key = `${cell.abc_class}${cell.xyz_class}`;
  return (
    <Card aria-live="polite">
      <CardHeader>
        <CardTitle>
          <h2 className="flex items-center gap-2">
            Cellule <ClassBadge value={key} />
          </h2>
        </CardTitle>
        <CardDescription>{cellMeaning(cell.abc_class, cell.xyz_class)}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <dl className="grid grid-cols-2 gap-3">
          <div>
            <dt className="text-xs text-muted-foreground">Produits</dt>
            <dd data-numeric className="text-headline font-bold tabular-nums">
              {formatNumber(cell.product_count)}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-muted-foreground">Part de la valeur</dt>
            <dd data-numeric className="text-headline font-bold tabular-nums">
              {formatPercent(cell.value_share)}
            </dd>
          </div>
        </dl>
        <div className="space-y-1">
          <h3 className="text-sm font-semibold">Conseil de gestion</h3>
          <p className="text-sm leading-snug">{cell.advice}</p>
        </div>
        {cell.needs_attention ? (
          <p className="text-sm leading-snug text-muted-foreground">
            Forte valeur et demande peu prévisible : ces produits apparaissent dans « Produits à
            surveiller » du tableau de bord.
          </p>
        ) : null}
        <Button variant="outline" size="sm" onClick={onClear}>
          <X strokeWidth={1.5} aria-hidden />
          Effacer la sélection
        </Button>
      </CardContent>
    </Card>
  );
}

// ─── Pareto and recent changes ────────────────────────────────────────

function ParetoCard({ summary }: { summary: string }) {
  const query = usePareto();
  return (
    <Card className="lg:col-span-2">
      <CardHeader>
        <CardTitle>
          <h2>Courbe de Pareto</h2>
        </CardTitle>
        <CardDescription>{summary}</CardDescription>
      </CardHeader>
      <CardContent>
        {query.isError ? (
          <ErrorState className="h-72" onRetry={() => void query.refetch()} />
        ) : !query.data ? (
          <Skeleton className="h-72 rounded-lg" />
        ) : (
          <ParetoChart
            height={288}
            summary={summary}
            thresholdA={query.data.threshold_a ?? 0.8}
            thresholdB={query.data.threshold_b ?? 0.95}
            items={query.data.points.map((point) => ({
              label: point.product.name,
              value: Number(point.consumption_value),
              abcClass: point.abc_class,
            }))}
          />
        )}
      </CardContent>
    </Card>
  );
}

function RecentChanges({ onShowAll }: { onShowAll: () => void }) {
  const query = useClassifications({
    changed: true,
    ordering: "-consumption_value",
    page: 1,
    page_size: 6,
  });
  const count = query.data?.count;
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2>Changements de classe</h2>
        </CardTitle>
        <CardDescription>Depuis la classification précédente.</CardDescription>
      </CardHeader>
      <CardContent>
        {query.isError ? (
          <ErrorState className="py-10" onRetry={() => void query.refetch()} />
        ) : !query.data ? (
          <ul aria-hidden className="space-y-2">
            {Array.from({ length: 5 }, (_, index) => (
              <li key={index}>
                <Skeleton className="h-10" />
              </li>
            ))}
          </ul>
        ) : query.data.results.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            Aucun produit n&apos;a changé de classe depuis la classification précédente.
          </p>
        ) : (
          <>
            <ul>
              {query.data.results.map((row) => (
                <li
                  key={row.id}
                  className="flex min-h-12 items-center gap-3 border-t border-border py-1.5 first:border-t-0"
                >
                  <div className="min-w-0 flex-1 leading-tight">
                    <Link
                      href={`/produits/${row.product.id}`}
                      title={row.product.name}
                      className="block truncate text-sm font-medium outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
                    >
                      {row.product.name}
                    </Link>
                    <span className="text-xs text-muted-foreground tabular-nums">
                      {formatWholeCurrency(row.consumption_value)}
                    </span>
                  </div>
                  <span className="flex items-center gap-1.5">
                    <ClassBadge value={row.previous_cell ?? EMPTY} />
                    <ArrowRight
                      className="size-3.5 text-muted-foreground"
                      strokeWidth={1.5}
                      aria-label="devient"
                    />
                    <ClassBadge value={row.cell} />
                  </span>
                </li>
              ))}
            </ul>
            {count !== undefined && count > query.data.results.length ? (
              <Button variant="link" size="sm" className="mt-2 px-0" onClick={onShowAll}>
                Voir les {formatNumber(count)} changements
              </Button>
            ) : null}
          </>
        )}
      </CardContent>
    </Card>
  );
}

// ─── Table ────────────────────────────────────────────────────────────

function classificationColumns(): ColumnDef<Classification>[] {
  return [
    {
      id: "reference",
      header: "Référence",
      enableSorting: false,
      cell: ({ row }) => (
        <span className="font-mono text-xs text-muted-foreground">
          {row.original.product.reference}
        </span>
      ),
      meta: { label: "Référence", className: "w-28" },
    },
    {
      id: "name",
      header: ({ column }) => <DataTableColumnHeader column={column} title="Produit" />,
      cell: ({ row }) => (
        <div className="max-w-64 min-w-0">
          <Tooltip>
            <TooltipTrigger asChild>
              <Link
                href={`/produits/${row.original.product.id}`}
                className="block truncate font-medium hover:underline"
              >
                {row.original.product.name}
              </Link>
            </TooltipTrigger>
            <TooltipContent>{row.original.product.name}</TooltipContent>
          </Tooltip>
          <p className="truncate text-xs text-muted-foreground">{row.original.product.category}</p>
        </div>
      ),
      enableHiding: false,
      meta: { label: "Produit" },
    },
    {
      id: "class",
      header: "Classe",
      enableSorting: false,
      cell: ({ row }) => <ClassCell abc={row.original.abc_class} xyz={row.original.xyz_class} />,
      meta: { label: "Classe", className: "w-20" },
    },
    {
      id: "previous",
      header: "Précédente",
      enableSorting: false,
      cell: ({ row }) =>
        row.original.previous_cell ? (
          <span
            className={cn(
              "font-mono text-xs",
              row.original.class_changed ? "font-semibold" : "text-muted-foreground",
            )}
          >
            {row.original.previous_cell}
          </span>
        ) : (
          <span className="text-muted-foreground">{EMPTY}</span>
        ),
      meta: { label: "Classe précédente", priority: "low", className: "w-24" },
    },
    {
      id: "value",
      header: ({ column }) => <DataTableColumnHeader column={column} title="Valeur consommée" />,
      cell: ({ row }) => formatWholeCurrency(row.original.consumption_value),
      meta: { label: "Valeur consommée", align: "right" },
    },
    {
      id: "share",
      header: "Part",
      enableSorting: false,
      cell: ({ row }) => formatPercent(row.original.value_share),
      meta: { label: "Part de la valeur", align: "right" },
    },
    {
      id: "cumulative",
      header: "Part cumulée",
      enableSorting: false,
      cell: ({ row }) => formatPercent(row.original.cumulative_share),
      meta: { label: "Part cumulée", align: "right", priority: "low" },
    },
    {
      id: "cv",
      header: ({ column }) => <DataTableColumnHeader column={column} title="CV" />,
      cell: ({ row }) => (
        <span className="tabular-nums">
          {row.original.cv === null ? EMPTY : formatRatio(row.original.cv)}
        </span>
      ),
      meta: { label: "Coefficient de variation", align: "right", className: "w-20" },
    },
    {
      id: "profile",
      header: () => <Term explanation={PROFILE_EXPLANATION}>Profil</Term>,
      enableSorting: false,
      cell: ({ row }) => row.original.demand_profile_display,
      meta: { label: "Profil de demande" },
    },
    {
      id: "demand",
      header: "Demande",
      enableSorting: false,
      cell: ({ row }) => formatNumber(row.original.demand_qty),
      meta: { label: "Demande (unités)", align: "right", priority: "low" },
    },
  ];
}

// ─── Page ─────────────────────────────────────────────────────────────

function PageSkeleton() {
  return (
    <div className="grid gap-6 lg:grid-cols-3" aria-hidden>
      <Skeleton className="h-[26rem] rounded-xl lg:col-span-2" />
      <Skeleton className="h-[26rem] rounded-xl" />
      <Skeleton className="h-96 rounded-xl lg:col-span-2" />
      <Skeleton className="h-96 rounded-xl" />
    </div>
  );
}

/**
 * « Classification ABC/XYZ »: the 3×3 matrix (a cell filters the table), the advice of
 * the selected cell, the Pareto chart, the latest class changes and the classified
 * products. Everything comes from the latest successful classification.
 */
export function ClassificationView() {
  const isAdmin = useSession().role === "ADMIN";
  const state = useTableUrlState(SORTABLE);
  const matrix = useClassificationMatrix();

  const rawCell = state.params.get("cellule")?.toUpperCase() ?? null;
  const selected = rawCell && CELLS.includes(rawCell) ? rawCell : null;
  const abcClasses = state.getAll("abc");
  const xyzClasses = state.getAll("xyz");
  const profiles = state.getAll("profil");
  const watch = state.params.get("surveiller") === "1";
  const changed = state.params.get("changements") === "1";

  const runId = matrix.data?.run_id ?? undefined;
  const query = useClassifications(
    {
      run: runId,
      search: state.query,
      cell: selected ? [selected] : undefined,
      abc_class: abcClasses.length > 0 ? abcClasses : undefined,
      xyz_class: xyzClasses.length > 0 ? xyzClasses : undefined,
      demand_profile: profiles.length > 0 ? profiles : undefined,
      needs_attention: watch ? true : undefined,
      changed: changed ? true : undefined,
      ordering: state.ordering,
      page: state.page,
      page_size: state.pageSize,
    },
    runId !== undefined,
  );
  const columns = useMemo(() => classificationColumns(), []);

  const chipsOf = (key: string, values: string[], label: (value: string) => string) =>
    values.map((value) => ({
      id: `${key}-${value}`,
      label: label(value),
      onRemove: () =>
        state.setAll(
          key,
          values.filter((other) => other !== value),
        ),
    }));
  const chips: FilterChip[] = [
    ...(selected
      ? [
          {
            id: "cellule",
            label: `Cellule ${selected}`,
            onRemove: () => state.update({ cellule: null }),
          },
        ]
      : []),
    ...chipsOf("abc", abcClasses, (value) => `Classe ${value}`),
    ...chipsOf("xyz", xyzClasses, (value) => `Classe ${value}`),
    ...chipsOf(
      "profil",
      profiles,
      (value) => PROFILE_OPTIONS.find((option) => option.value === value)?.label ?? value,
    ),
    ...(watch
      ? [
          {
            id: "surveiller",
            label: "À surveiller",
            onRemove: () => state.update({ surveiller: null }),
          },
        ]
      : []),
    ...(changed
      ? [
          {
            id: "changements",
            label: "Classe changée",
            onRemove: () => state.update({ changements: null }),
          },
        ]
      : []),
  ];

  const selectCell = (cell: string | null) => state.update({ cellule: cell });
  const data = matrix.data;
  const period =
    data?.period_start && data.period_end
      ? `Valeur consommée du ${formatDate(data.period_start)} au ${formatDate(data.period_end)}`
      : "Valeur consommée et régularité de la demande de chaque produit";

  const header = (
    <PageHeader
      title="Classification ABC/XYZ"
      description={
        data?.run_id && data.finished_at ? (
          <>
            {period} ·{" "}
            <Link
              href={`/analyses?execution=${data.run_id}`}
              className="text-link underline underline-offset-2"
            >
              Mis à jour le {formatDateTime(data.finished_at)}
            </Link>
          </>
        ) : (
          `${period}.`
        )
      }
    />
  );

  if (matrix.isError) {
    return (
      <div className="flex flex-col gap-6">
        {header}
        <Card>
          <ErrorState onRetry={() => void matrix.refetch()} />
        </Card>
      </div>
    );
  }
  if (!data) {
    return (
      <div className="flex flex-col gap-6">
        {header}
        <PageSkeleton />
      </div>
    );
  }
  if (data.run_id === null) {
    return (
      <div className="flex flex-col gap-6">
        {header}
        <Card>
          <EmptyState
            icon={Grid3x3}
            title="La classification n'a pas encore été calculée"
            description={
              isAdmin
                ? "Lancez-la depuis Analyses ; elle est aussi recalculée chaque nuit à 02:00 si l'analyse nocturne est activée."
                : "Elle est calculée chaque nuit, ou lancée par un administrateur depuis Analyses."
            }
            action={
              <Button variant="outline" asChild>
                <Link href="/analyses">Voir les analyses</Link>
              </Button>
            }
          />
        </Card>
      </div>
    );
  }

  const count = query.data?.count;
  const hasFilters = Boolean(state.query) || chips.length > 0;
  const paretoSummary =
    data.explanations[0] ?? "Valeur consommée par produit, du plus au moins consommé.";

  return (
    <div className="flex flex-col gap-6">
      {header}
      <div className="grid gap-6 lg:grid-cols-3">
        <MatrixCard matrix={data} selected={selected} onSelect={selectCell} />
        <AdvicePanel matrix={data} selected={selected} onClear={() => selectCell(null)} />
        <ParetoCard summary={paretoSummary} />
        <RecentChanges
          onShowAll={() => {
            state.update({ changements: "1", cellule: null });
            document.getElementById("produits-classes")?.scrollIntoView({ block: "start" });
          }}
        />
      </div>
      <section id="produits-classes" aria-label="Produits classés" className="scroll-mt-20">
        <DataTable
          label="Produits classés"
          columns={columns}
          data={query.data?.results ?? []}
          getRowId={(row) => String(row.id)}
          rowCount={count ?? 0}
          pagination={state.pagination}
          onPaginationChange={state.onPaginationChange}
          sorting={state.sorting}
          onSortingChange={state.onSortingChange}
          isLoading={query.isPending}
          isError={query.isError}
          onRetry={() => void query.refetch()}
          emptyState={
            <EmptyState
              icon={Grid3x3}
              title={selected ? `Aucun produit en ${selected}` : "Aucun produit pour ces critères"}
              description="Choisissez une autre cellule, modifiez la recherche ou retirez des filtres."
              action={
                <Button variant="outline" onClick={state.reset}>
                  Réinitialiser les filtres
                </Button>
              }
            />
          }
          toolbar={(table) => (
            <DataTableToolbar
              table={table}
              search={state.search}
              onSearchChange={state.setSearch}
              searchPlaceholder="Rechercher un nom ou une référence…"
              chips={chips}
              onReset={state.reset}
              filters={
                <>
                  <DataTableFacetedFilter
                    title="Classe ABC"
                    options={ABC_OPTIONS}
                    selected={abcClasses}
                    onSelectedChange={(values) => state.setAll("abc", values)}
                  />
                  <DataTableFacetedFilter
                    title="Classe XYZ"
                    options={XYZ_OPTIONS}
                    selected={xyzClasses}
                    onSelectedChange={(values) => state.setAll("xyz", values)}
                  />
                  <DataTableFacetedFilter
                    title="Profil"
                    options={PROFILE_OPTIONS}
                    selected={profiles}
                    onSelectedChange={(values) => state.setAll("profil", values)}
                  />
                  <Button
                    variant={watch ? "secondary" : "outline"}
                    aria-pressed={watch}
                    onClick={() => state.update({ surveiller: watch ? null : "1" })}
                  >
                    À surveiller
                  </Button>
                </>
              }
            />
          )}
        />
        {count !== undefined ? (
          <p className="sr-only" aria-live="polite">
            {hasFilters
              ? `${countLabel(count, "produit")} correspondant aux filtres.`
              : `${countLabel(count, "produit")} classés.`}
          </p>
        ) : null}
      </section>
      <p className="text-xs text-muted-foreground">
        <Term explanation={CV_EXPLANATION}>CV</Term> : coefficient de variation de la demande
        mensuelle. <Term explanation={PROFILE_EXPLANATION}>Profil</Term> : forme de la demande
        hebdomadaire, qui guide le choix des modèles de prévision.
      </p>
    </div>
  );
}
