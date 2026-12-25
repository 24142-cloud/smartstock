"use client";

import type { ColumnDef } from "@tanstack/react-table";
import { ShieldAlert, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo } from "react";

import { DataTableColumnHeader } from "@/components/data-table/column-header";
import { DataTable } from "@/components/data-table/data-table";
import { DataTableFacetedFilter } from "@/components/data-table/faceted-filter";
import { PeriodFilter, periodLabel } from "@/components/data-table/period-filter";
import { DataTableRowActions } from "@/components/data-table/row-actions";
import { DataTableToolbar, type FilterChip } from "@/components/data-table/toolbar";
import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/states/empty-state";
import { RISK_LEVEL, RiskBadge, type RiskLevel } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useMovementAuthors } from "@/features/movements/api";
import { idsFrom, useTableUrlState } from "@/hooks/use-table-url-state";
import { countLabel, formatDateTime } from "@/lib/format";

import { useAnomalies, type Anomaly, type AnomalyFilters } from "./api";
import { ANOMALY_KINDS, KIND_OPTIONS, NEW_TAB, STATUS_TABS, ScoreBar } from "./labels";

const SORTABLE = { occurred_at: "occurred_at", score: "score" };
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const RISK_OPTIONS = (Object.keys(RISK_LEVEL) as RiskLevel[]).map((value) => ({
  value,
  label: RISK_LEVEL[value].label,
}));

const DESCRIPTIONS: Record<string, string> = {
  NEW: "Les mouvements jugés suspects par les règles et les modèles, à vérifier : confirmez, justifiez ou écartez chacun.",
  CONFIRMED: "Les anomalies confirmées par une vérification : des erreurs ou des pertes réelles.",
  JUSTIFIED:
    "Les anomalies expliquées par une raison connue. Elles ne seront plus signalées pour le même motif.",
  FALSE_POSITIVE:
    "Les signalements écartés. Leurs mouvements ne servent plus à l'apprentissage et ne seront plus signalés pour le même motif.",
};

/** Date, product, type, user, risk and score of each anomaly; a row opens its page. */
function useColumns(): ColumnDef<Anomaly>[] {
  const router = useRouter();
  return useMemo<ColumnDef<Anomaly>[]>(
    () => [
      {
        id: "occurred_at",
        accessorKey: "occurred_at",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Date" />,
        cell: ({ row }) => (
          <span className="whitespace-nowrap tabular-nums">
            {formatDateTime(row.original.occurred_at)}
          </span>
        ),
        meta: { label: "Date", className: "w-36" },
      },
      {
        id: "product",
        accessorFn: (anomaly) => anomaly.product.name,
        header: "Produit",
        enableSorting: false,
        enableHiding: false,
        cell: ({ row }) => (
          <div className="max-w-56 min-w-0 leading-tight">
            <Tooltip>
              <TooltipTrigger asChild>
                <Link
                  href={`/anomalies/${row.original.id}`}
                  onClick={(event) => event.stopPropagation()}
                  className="block truncate font-medium hover:underline"
                >
                  {row.original.product.name}
                </Link>
              </TooltipTrigger>
              <TooltipContent>{row.original.product.name}</TooltipContent>
            </Tooltip>
            <p className="truncate font-mono text-xs text-muted-foreground">
              {row.original.product.reference}
            </p>
          </div>
        ),
        meta: { label: "Produit" },
      },
      {
        id: "kind",
        accessorKey: "kind",
        header: "Type",
        enableSorting: false,
        cell: ({ row }) => (
          <div className="max-w-60 min-w-0 leading-tight">
            <p className="truncate">{ANOMALY_KINDS[row.original.kind].label}</p>
            <p className="truncate text-xs text-muted-foreground">{row.original.explanation}</p>
          </div>
        ),
        meta: { label: "Type" },
      },
      {
        id: "user",
        accessorFn: (anomaly) => anomaly.user?.full_name ?? "",
        header: "Saisi par",
        enableSorting: false,
        cell: ({ row }) => (
          <span className="whitespace-nowrap">
            {row.original.user?.full_name ?? <span className="text-muted-foreground">—</span>}
          </span>
        ),
        meta: { label: "Saisi par", priority: "low" },
      },
      {
        id: "risk",
        accessorKey: "risk_level",
        header: "Risque",
        enableSorting: false,
        cell: ({ row }) => <RiskBadge level={row.original.risk_level} />,
        meta: { label: "Risque", className: "w-32" },
      },
      {
        id: "score",
        accessorKey: "score",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Score" />,
        cell: ({ row }) => (
          <ScoreBar
            score={row.original.score}
            level={row.original.risk_level}
            className="pr-2 whitespace-nowrap"
          />
        ),
        meta: { label: "Score", className: "w-36" },
      },
      {
        id: "actions",
        enableHiding: false,
        enableSorting: false,
        header: () => <span className="sr-only">Actions</span>,
        cell: ({ row }) => (
          <DataTableRowActions
            label={`${ANOMALY_KINDS[row.original.kind].label} · ${row.original.product.name}`}
            actions={[
              {
                label: "Voir l'anomalie",
                onSelect: () => router.push(`/anomalies/${row.original.id}`),
              },
              {
                label: "Voir le produit",
                onSelect: () => router.push(`/produits/${row.original.product.id}`),
              },
            ]}
          />
        ),
        meta: { pin: "right", className: "w-12" },
      },
    ],
    [router],
  );
}

/** « Anomalies »: the suspicious movements by review status, riskiest first. */
export function AnomaliesView() {
  const router = useRouter();
  const state = useTableUrlState(SORTABLE);
  const authors = useMovementAuthors();
  const columns = useColumns();

  const tab = STATUS_TABS.find((entry) => entry.slug === state.params.get("statut")) ?? NEW_TAB;
  const risks = state.getAll("risque");
  const kinds = state.getAll("type");
  const users = state.getAll("saisi_par");
  const from = state.params.get("du") ?? undefined;
  const to = state.params.get("au") ?? undefined;
  const period = {
    from: from && DAY.test(from) ? from : undefined,
    to: to && DAY.test(to) ? to : undefined,
  };
  const filters: AnomalyFilters = {
    status: [tab.value],
    risk_level: risks.length > 0 ? risks : undefined,
    kind: kinds.length > 0 ? kinds : undefined,
    user: idsFrom(users),
    search: state.query,
    date_from: period.from,
    date_to: period.to,
    // New ones are worked through riskiest first; reviewed ones by date.
    ordering: state.ordering ?? (tab.value === "NEW" ? "-score" : "-occurred_at"),
    page: state.page,
    page_size: state.pageSize,
  };
  const query = useAnomalies(filters);

  const authorOptions = (authors.data ?? []).map((author) => ({
    value: String(author.id),
    label: author.full_name,
  }));
  const periodText = periodLabel(period);
  const chips: FilterChip[] = [
    ...(periodText
      ? [{ id: "periode", label: periodText, onRemove: () => state.update({ du: null, au: null }) }]
      : []),
    ...risks.map((value) => ({
      id: `risque-${value}`,
      label: RISK_LEVEL[value as RiskLevel]?.label ?? value,
      onRemove: () =>
        state.setAll(
          "risque",
          risks.filter((other) => other !== value),
        ),
    })),
    ...kinds.map((value) => ({
      id: `type-${value}`,
      label: ANOMALY_KINDS[value as keyof typeof ANOMALY_KINDS]?.label ?? value,
      onRemove: () =>
        state.setAll(
          "type",
          kinds.filter((other) => other !== value),
        ),
    })),
    ...users.map((value) => ({
      id: `saisi-${value}`,
      label: authorOptions.find((option) => option.value === value)?.label ?? "Utilisateur",
      onRemove: () =>
        state.setAll(
          "saisi_par",
          users.filter((other) => other !== value),
        ),
    })),
  ];

  const count = query.data?.count;
  const hasFilters = Boolean(filters.search) || chips.length > 0;
  const resetFilters = () => {
    state.setSearch("");
    router.replace(tab.value === "NEW" ? "/anomalies" : `/anomalies?statut=${tab.slug}`, {
      scroll: false,
    });
  };

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Anomalies"
        description={
          count !== undefined && tab.value === "NEW" && !hasFilters
            ? count === 0
              ? "Aucune anomalie à vérifier : tous les signalements ont été traités."
              : `${countLabel(count, "anomalie")} à vérifier : confirmez, justifiez ou écartez chacune.`
            : DESCRIPTIONS[tab.value]
        }
      />
      <Tabs
        className="gap-6"
        value={tab.slug}
        onValueChange={(value) =>
          state.update({ statut: value === NEW_TAB.slug ? null : value, tri: null })
        }
      >
        <TabsList>
          {STATUS_TABS.map((entry) => (
            <TabsTrigger key={entry.slug} value={entry.slug}>
              {entry.label}
            </TabsTrigger>
          ))}
        </TabsList>
        <TabsContent value={tab.slug}>
          <DataTable
            label={`Anomalies : ${tab.label.toLowerCase()}`}
            columns={columns}
            data={query.data?.results ?? []}
            getRowId={(anomaly) => String(anomaly.id)}
            rowCount={count ?? 0}
            pagination={state.pagination}
            onPaginationChange={state.onPaginationChange}
            sorting={state.sorting}
            onSortingChange={state.onSortingChange}
            onRowClick={(anomaly) => router.push(`/anomalies/${anomaly.id}`)}
            isLoading={query.isPending}
            isError={query.isError}
            onRetry={() => void query.refetch()}
            emptyState={
              hasFilters ? (
                <EmptyState
                  icon={ShieldAlert}
                  title="Aucune anomalie pour ces critères"
                  description="Élargissez la période, modifiez la recherche ou retirez des filtres."
                  action={
                    <Button variant="outline" onClick={resetFilters}>
                      Réinitialiser les filtres
                    </Button>
                  }
                />
              ) : tab.value === "NEW" ? (
                <EmptyState
                  icon={ShieldCheck}
                  title="Aucune anomalie à vérifier"
                  description="La détection tourne chaque nuit ; les nouveaux signalements apparaîtront ici."
                />
              ) : (
                <EmptyState
                  icon={ShieldAlert}
                  title={`Aucune anomalie dans « ${tab.label} »`}
                  description="Les anomalies vérifiées avec ce résultat apparaîtront ici."
                />
              )
            }
            toolbar={(table) => (
              <DataTableToolbar
                table={table}
                search={state.search}
                onSearchChange={state.setSearch}
                searchPlaceholder="Produit ou référence…"
                chips={chips}
                onReset={resetFilters}
                filters={
                  <>
                    <DataTableFacetedFilter
                      title="Risque"
                      options={RISK_OPTIONS}
                      selected={risks}
                      onSelectedChange={(values) => state.setAll("risque", values)}
                    />
                    <DataTableFacetedFilter
                      title="Type"
                      options={KIND_OPTIONS}
                      selected={kinds}
                      onSelectedChange={(values) => state.setAll("type", values)}
                    />
                    <DataTableFacetedFilter
                      title="Saisi par"
                      options={authorOptions}
                      selected={users}
                      onSelectedChange={(values) => state.setAll("saisi_par", values)}
                    />
                    <PeriodFilter
                      title="Date"
                      value={period}
                      onValueChange={(next) =>
                        state.update({ du: next.from ?? null, au: next.to ?? null })
                      }
                    />
                  </>
                }
              />
            )}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}
