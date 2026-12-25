"use client";

import type { ColumnDef } from "@tanstack/react-table";
import { TrendingUp } from "lucide-react";
import Link from "next/link";
import { useMemo } from "react";

import { DataTableColumnHeader } from "@/components/data-table/column-header";
import { DataTable } from "@/components/data-table/data-table";
import { DataTableFacetedFilter } from "@/components/data-table/faceted-filter";
import { DataTableToolbar, type FilterChip } from "@/components/data-table/toolbar";
import { KpiTile } from "@/components/kpi-tile";
import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/states/empty-state";
import { ErrorState } from "@/components/states/error-state";
import { ValuePill } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { ABC_OPTIONS, ClassCell } from "@/features/analytics/classes";
import { useTableUrlState } from "@/hooks/use-table-url-state";
import { useSession } from "@/lib/auth/session";
import {
  countLabel,
  EMPTY,
  formatDate,
  formatDateTime,
  formatPercent,
  formatQuantity,
} from "@/lib/format";

import { useForecastOverview, useForecastSummary, type ForecastOverviewItem } from "./api";
import {
  CONFIDENCE_OPTIONS,
  ConfidenceBadge,
  ForecastTerm,
  PROFILE_OPTIONS,
  TREND_OPTIONS,
  TrendBadge,
} from "./labels";

/** Table columns → the API's `ordering` fields. */
const SORTABLE: Record<string, string> = {
  name: "name",
  expected: "expected_qty",
};

/** `is_low_confidence` from the « Confiance » filter: one value selected, else no filter. */
function confidenceFilter(values: string[]): boolean | undefined {
  if (values.length !== 1) return undefined;
  return values[0] === "faible";
}

function overviewColumns(weeks: number): ColumnDef<ForecastOverviewItem>[] {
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
      meta: { label: "Référence", priority: "low", className: "w-28" },
    },
    {
      id: "name",
      header: ({ column }) => <DataTableColumnHeader column={column} title="Produit" />,
      cell: ({ row }) => (
        <div className="max-w-52 min-w-0">
          <Tooltip>
            <TooltipTrigger asChild>
              <Link
                href={`/previsions/${row.original.product.id}`}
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
      id: "model",
      header: "Modèle retenu",
      enableSorting: false,
      cell: ({ row }) => (
        <div className="max-w-36 min-w-0" title={row.original.model_label}>
          <p className="truncate">{row.original.model_label}</p>
          <p className="truncate text-xs text-muted-foreground">
            {row.original.demand_profile_display}
          </p>
        </div>
      ),
      meta: { label: "Modèle retenu" },
    },
    {
      id: "accuracy",
      header: () => <ForecastTerm term="accuracy">Précision</ForecastTerm>,
      enableSorting: false,
      cell: ({ row }) => (
        <div className="text-right">
          <p className="tabular-nums">{formatPercent(row.original.accuracy)}</p>
          <p className="text-xs text-muted-foreground">
            {row.original.beats_naive ? "bat la référence" : "référence naïve"}
          </p>
        </div>
      ),
      meta: { label: "Précision en test", align: "right" },
    },
    {
      id: "realized",
      header: () => <ForecastTerm term="realized">Précision réalisée</ForecastTerm>,
      enableSorting: false,
      cell: ({ row }) =>
        row.original.realized_weeks > 0 ? (
          <div className="text-right">
            <p className="tabular-nums">{formatPercent(row.original.realized_accuracy)}</p>
            <p className="text-xs text-muted-foreground">
              {countLabel(row.original.realized_weeks, "semaine")}
            </p>
          </div>
        ) : (
          <span className="text-xs text-muted-foreground">Pas encore mesurée</span>
        ),
      meta: { label: "Précision réalisée", align: "right" },
    },
    {
      id: "expected",
      header: ({ column }) => (
        <DataTableColumnHeader column={column} title={`Prévu (${weeks} sem.)`} />
      ),
      cell: ({ row }) => (
        <div className="text-right">
          <p className="font-medium tabular-nums">{formatQuantity(row.original.expected_qty)}</p>
          <p className="text-xs text-muted-foreground tabular-nums">
            {row.original.expected_lower === null
              ? EMPTY
              : `${formatQuantity(row.original.expected_lower)} à ${formatQuantity(row.original.expected_upper)}`}
          </p>
        </div>
      ),
      meta: { label: "Demande prévue", align: "right" },
    },
    {
      id: "trend",
      header: "Tendance",
      enableSorting: false,
      cell: ({ row }) => (
        <TrendBadge direction={row.original.trend_direction} label={row.original.trend_label} />
      ),
      meta: { label: "Tendance", className: "w-28" },
    },
    {
      id: "confidence",
      header: () => <ForecastTerm term="lowConfidence">Confiance</ForecastTerm>,
      enableSorting: false,
      cell: ({ row }) => <ConfidenceBadge low={row.original.is_low_confidence} />,
      meta: { label: "Confiance" },
    },
    {
      id: "class",
      header: "Classe",
      enableSorting: false,
      cell: ({ row }) =>
        row.original.abc_class ? (
          <ClassCell abc={row.original.abc_class} xyz={row.original.xyz_class} />
        ) : (
          <span className="text-muted-foreground">{EMPTY}</span>
        ),
      meta: { label: "Classe", priority: "low", className: "w-20" },
    },
  ];
}

function SummarySkeleton() {
  return (
    <div className="flex flex-col gap-6" aria-hidden>
      <div className="grid gap-6 md:grid-cols-3">
        <Skeleton className="h-[8.5rem] rounded-xl" />
        <Skeleton className="h-[8.5rem] rounded-xl" />
        <Skeleton className="h-[8.5rem] rounded-xl" />
      </div>
      <Skeleton className="h-[4.5rem] rounded-xl" />
      <Skeleton className="h-96 rounded-xl" />
    </div>
  );
}

/**
 * « Prévisions »: how good the forecasts are (model accuracy against the naive baseline,
 * realized accuracy, low-confidence products, the models chosen most often), then one
 * row per product with its expected demand over the horizon. Everything comes from the
 * latest successful forecast run.
 */
export function ForecastsView() {
  const isAdmin = useSession().role === "ADMIN";
  const state = useTableUrlState(SORTABLE);
  const summary = useForecastSummary();

  const abcClasses = state.getAll("abc");
  const profiles = state.getAll("profil");
  const confidence = state.getAll("confiance");
  const trends = state.getAll("tendance");

  const ready = summary.data?.run_id != null;
  const query = useForecastOverview(
    {
      search: state.query,
      abc_class: abcClasses.length > 0 ? abcClasses : undefined,
      demand_profile: profiles.length > 0 ? profiles : undefined,
      is_low_confidence: confidenceFilter(confidence),
      trend: trends.length > 0 ? trends : undefined,
      ordering: state.ordering,
      page: state.page,
      page_size: state.pageSize,
    },
    ready,
  );
  const weeks = summary.data?.horizon_weeks ?? 4;
  const columns = useMemo(() => overviewColumns(weeks), [weeks]);

  const chipsOf = (key: string, values: string[], options: { value: string; label: string }[]) =>
    values.map((value) => ({
      id: `${key}-${value}`,
      label: options.find((option) => option.value === value)?.label ?? value,
      onRemove: () =>
        state.setAll(
          key,
          values.filter((other) => other !== value),
        ),
    }));
  const chips: FilterChip[] = [
    ...chipsOf("abc", abcClasses, ABC_OPTIONS),
    ...chipsOf("profil", profiles, PROFILE_OPTIONS),
    ...chipsOf("confiance", confidence, CONFIDENCE_OPTIONS),
    ...chipsOf("tendance", trends, TREND_OPTIONS),
  ];

  const data = summary.data;
  const period =
    data?.period_start && data.period_end
      ? `Demande prévue du ${formatDate(data.period_start)} au ${formatDate(data.period_end)}`
      : "Demande prévue de chaque produit pour les prochaines semaines";
  const header = (
    <PageHeader
      title="Prévisions"
      description={
        data?.run_id && data.finished_at ? (
          <>
            {period} ·{" "}
            <Link
              href={`/analyses?execution=${data.run_id}`}
              className="text-link underline underline-offset-2"
            >
              Mises à jour le {formatDateTime(data.finished_at)}
            </Link>
          </>
        ) : (
          `${period}.`
        )
      }
    />
  );

  if (summary.isError) {
    return (
      <div className="flex flex-col gap-6">
        {header}
        <Card>
          <ErrorState onRetry={() => void summary.refetch()} />
        </Card>
      </div>
    );
  }
  if (!data) {
    return (
      <div className="flex flex-col gap-6">
        {header}
        <SummarySkeleton />
      </div>
    );
  }
  if (data.run_id === null) {
    return (
      <div className="flex flex-col gap-6">
        {header}
        <Card>
          <EmptyState
            icon={TrendingUp}
            title="Les prévisions n'ont pas encore été calculées"
            description={
              isAdmin
                ? "Lancez-les depuis Analyses ; elles sont aussi recalculées chaque nuit à 02:00 si l'analyse nocturne est activée."
                : "Elles sont calculées chaque nuit, ou lancées par un administrateur depuis Analyses."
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
  const lowConfidence = data.low_confidence;

  return (
    <div className="flex flex-col gap-6">
      {header}
      <div className="grid gap-6 md:grid-cols-3">
        <KpiTile
          label="Précision des modèles"
          value={formatPercent(data.accuracy)}
          hint={
            data.naive_accuracy === null
              ? "Mesurée en testant chaque modèle sur les dernières semaines."
              : `Référence naïve : ${formatPercent(data.naive_accuracy)} · un modèle fait mieux pour ${formatPercent(data.beats_naive_share)} des produits.`
          }
        />
        <KpiTile
          label="Précision réalisée"
          value={data.realized.weeks > 0 ? formatPercent(data.realized.accuracy) : EMPTY}
          hint={
            data.realized.weeks > 0
              ? `Prévisions passées comparées à la demande réelle, sur ${countLabel(data.realized.weeks, "semaine")}.`
              : "Mesurée quand les semaines prévues seront écoulées."
          }
        />
        <KpiTile
          label="Confiance faible"
          value={formatQuantity(lowConfidence)}
          tone={lowConfidence > 0 ? "warning" : "default"}
          hint={
            lowConfidence > 0
              ? `${countLabel(lowConfidence, "produit")} avec moins de 8 semaines d'historique : prévision approximative.`
              : "Tous les produits ont assez d'historique."
          }
        />
      </div>
      {data.wins.length > 0 ? (
        <Card className="flex flex-col gap-3 px-6 py-4 lg:flex-row lg:items-center lg:gap-6">
          <h2 className="shrink-0 text-sm font-semibold">Modèles retenus le plus souvent</h2>
          <ul className="flex flex-wrap gap-2" aria-label="Modèles retenus le plus souvent">
            {data.wins.slice(0, 6).map((win) => (
              <li key={win.model_name}>
                <ValuePill>
                  {win.label}
                  <span className="ml-1.5 font-semibold tabular-nums">{win.count}</span>
                </ValuePill>
              </li>
            ))}
          </ul>
        </Card>
      ) : null}
      <section aria-label="Prévisions par produit">
        <DataTable
          label="Prévisions par produit"
          columns={columns}
          data={query.data?.results ?? []}
          getRowId={(row) => String(row.product.id)}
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
              icon={TrendingUp}
              title="Aucun produit pour ces critères"
              description="Modifiez la recherche ou retirez des filtres."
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
                    title="Profil"
                    options={PROFILE_OPTIONS}
                    selected={profiles}
                    onSelectedChange={(values) => state.setAll("profil", values)}
                  />
                  <DataTableFacetedFilter
                    title="Confiance"
                    options={CONFIDENCE_OPTIONS}
                    selected={confidence}
                    onSelectedChange={(values) => state.setAll("confiance", values)}
                  />
                  <DataTableFacetedFilter
                    title="Tendance"
                    options={TREND_OPTIONS}
                    selected={trends}
                    onSelectedChange={(values) => state.setAll("tendance", values)}
                  />
                </>
              }
            />
          )}
        />
        {count !== undefined ? (
          <p className="sr-only" aria-live="polite">
            {hasFilters
              ? `${countLabel(count, "produit")} correspondant aux filtres.`
              : `${countLabel(count, "produit")} prévus.`}
          </p>
        ) : null}
      </section>
      <p className="text-xs text-pretty text-muted-foreground">
        Estimations statistiques, pas des garanties.{" "}
        <ForecastTerm term="accuracy">Précision</ForecastTerm> : 100 % moins l&apos;erreur{" "}
        <ForecastTerm term="wape">WAPE</ForecastTerm>. La fourchette sous la demande prévue est
        l&apos;<ForecastTerm term="interval">intervalle à 80 %</ForecastTerm>.
      </p>
    </div>
  );
}
