"use client";

import type { ColumnDef } from "@tanstack/react-table";
import { BellRing, CheckCircle2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useMemo, useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { DataTableColumnHeader } from "@/components/data-table/column-header";
import { DataTable } from "@/components/data-table/data-table";
import { DataTableFacetedFilter } from "@/components/data-table/faceted-filter";
import { PeriodFilter, periodLabel } from "@/components/data-table/period-filter";
import { DataTableRowActions, type RowAction } from "@/components/data-table/row-actions";
import { DataTableToolbar, type FilterChip } from "@/components/data-table/toolbar";
import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/states/empty-state";
import { StatusBadge, StockStatusBadge, type BadgeTone } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useMovementSheet } from "@/features/movements/movement-sheet";
import { CreateOrderFromRecommendation } from "@/features/replenishment/create-orders-dialog";
import { useTableUrlState } from "@/hooks/use-table-url-state";
import { useHydrated } from "@/hooks/use-hydrated";
import { messageOf } from "@/lib/api/client";
import { countLabel, formatDateTime, formatQuantity, formatRelative } from "@/lib/format";

import {
  useAlerts,
  useNotificationSummary,
  useResolveAlert,
  type Alert,
  type AlertFilters,
  type AlertType,
} from "./api";

const SORTABLE = { created_at: "created_at" };

export const ALERT_TYPES: Record<AlertType, { label: string; tone: BadgeTone }> = {
  OUT_OF_STOCK: { label: "Rupture de stock", tone: "danger" },
  LOW_STOCK: { label: "Stock faible", tone: "warning" },
  CLASS_CHANGE: { label: "Changement de classe", tone: "info" },
};
const TYPE_OPTIONS = (Object.keys(ALERT_TYPES) as AlertType[]).map((value) => ({
  value,
  label: ALERT_TYPES[value].label,
}));
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const STOCK_ALERTS: AlertType[] = ["LOW_STOCK", "OUT_OF_STOCK"];

/** « Alertes »: what needs attention now, and the history of resolved alerts. */
export function AlertsView() {
  const router = useRouter();
  const state = useTableUrlState(SORTABLE);
  const openMovement = useMovementSheet();
  const summary = useNotificationSummary();
  const resolve = useResolveAlert();
  const [resolving, setResolving] = useState<Alert | null>(null);
  const [ordering, setOrdering] = useState<number | null>(null);
  const closeOrdering = useCallback(() => setOrdering(null), []);
  // Reference time for « il y a 2 h », taken when the page opens.
  const [now] = useState(() => new Date());

  const history = state.params.get("vue") === "historique";
  const types = state.getAll("type");
  const from = state.params.get("du") ?? undefined;
  const to = state.params.get("au") ?? undefined;
  const period = {
    from: from && DAY.test(from) ? from : undefined,
    to: to && DAY.test(to) ? to : undefined,
  };
  const filters: AlertFilters = {
    status: history ? "resolved" : "open",
    type: types.length > 0 ? types : undefined,
    search: state.query,
    date_from: period.from,
    date_to: period.to,
    ordering: state.ordering,
    page: state.page,
    page_size: state.pageSize,
  };
  const query = useAlerts(filters);

  const periodText = periodLabel(period);
  const chips: FilterChip[] = [
    ...(periodText
      ? [{ id: "periode", label: periodText, onRemove: () => state.update({ du: null, au: null }) }]
      : []),
    ...types.map((value) => ({
      id: `type-${value}`,
      label: ALERT_TYPES[value as AlertType]?.label ?? value,
      onRemove: () =>
        state.setAll(
          "type",
          types.filter((other) => other !== value),
        ),
    })),
  ];

  const columns = useMemo<ColumnDef<Alert>[]>(() => {
    const list: ColumnDef<Alert>[] = [
      {
        id: "type",
        accessorKey: "type",
        header: "Alerte",
        enableSorting: false,
        enableHiding: false,
        cell: ({ row }) => {
          const entry = ALERT_TYPES[row.original.type];
          return <StatusBadge tone={entry.tone}>{entry.label}</StatusBadge>;
        },
        meta: { label: "Type d'alerte", className: "w-44" },
      },
      {
        id: "product",
        accessorFn: (alert) => alert.product.name,
        header: "Produit",
        enableSorting: false,
        enableHiding: false,
        cell: ({ row }) => (
          <div className="max-w-64 min-w-0 leading-tight">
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
            <p className="truncate font-mono text-xs text-muted-foreground">
              {row.original.product.reference}
            </p>
          </div>
        ),
        meta: { label: "Produit" },
      },
      {
        id: "message",
        accessorKey: "message",
        header: history ? "Au déclenchement" : "Constat",
        enableSorting: false,
        cell: ({ row }) => (
          <span className="block max-w-72 truncate text-muted-foreground">
            {row.original.message}
          </span>
        ),
        meta: { label: "Message", priority: "low" },
      },
      {
        id: "stock",
        accessorFn: (alert) => alert.product.quantity,
        header: "Stock actuel",
        enableSorting: false,
        cell: ({ row }) => (
          <div className="flex items-center justify-end gap-3">
            <div className="text-right leading-tight">
              <p className="font-medium">{formatQuantity(row.original.product.quantity)}</p>
              <p className="text-xs text-muted-foreground">
                seuil {formatQuantity(row.original.product.min_threshold)}
              </p>
            </div>
            <StockStatusBadge status={row.original.product.stock_status} />
          </div>
        ),
        meta: { label: "Stock actuel", align: "right" },
      },
      {
        id: "created_at",
        accessorKey: "created_at",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Ouverte" />,
        cell: ({ row }) => (
          <div className="leading-tight whitespace-nowrap tabular-nums">
            <p>{formatRelative(row.original.created_at, now)}</p>
            <p className="text-xs text-muted-foreground">
              {formatDateTime(row.original.created_at)}
            </p>
          </div>
        ),
        meta: { label: "Ouverte le" },
      },
    ];
    if (history) {
      list.push({
        id: "resolved_at",
        accessorKey: "resolved_at",
        header: "Résolue",
        enableSorting: false,
        cell: ({ row }) => (
          <div className="leading-tight whitespace-nowrap tabular-nums">
            <p>{formatDateTime(row.original.resolved_at)}</p>
            <p className="text-xs text-muted-foreground">
              {row.original.resolved_by
                ? `par ${row.original.resolved_by.full_name}`
                : "automatiquement, par une entrée de stock"}
            </p>
          </div>
        ),
        meta: { label: "Résolue le" },
      });
    }
    list.push({
      id: "actions",
      enableHiding: false,
      enableSorting: false,
      header: () => <span className="sr-only">Actions</span>,
      cell: ({ row }) => {
        const alert = row.original;
        const actions: RowAction[] = [
          {
            label: "Voir le produit",
            onSelect: () => router.push(`/produits/${alert.product.id}`),
          },
        ];
        if (!history && STOCK_ALERTS.includes(alert.type)) {
          actions.push({
            label: "Enregistrer une entrée",
            onSelect: () => openMovement({ type: "IN", productId: alert.product.id }),
          });
          // With an open recommendation, the order takes its quantity (review dialog);
          // otherwise the new order form, prefilled with the product.
          const recommendation = alert.open_recommendation_id;
          actions.push({
            label: "Créer la commande",
            onSelect: () =>
              recommendation !== null
                ? setOrdering(recommendation)
                : router.push(`/commandes/nouveau?produit=${alert.product.id}`),
          });
        }
        if (!history && alert.type === "CLASS_CHANGE") {
          actions.push({
            label: "Clôturer l'alerte",
            separated: true,
            onSelect: () => setResolving(alert),
          });
        }
        return (
          <DataTableRowActions
            label={`${ALERT_TYPES[alert.type].label} · ${alert.product.name}`}
            actions={actions}
          />
        );
      },
      meta: { pin: "right", className: "w-12" },
    });
    return list;
  }, [history, now, openMovement, router]);

  const count = query.data?.count;
  // The header's bell may have loaded the summary before this section hydrates.
  const hydrated = useHydrated();
  const openCount = hydrated ? summary.data?.open_alerts_count : undefined;
  const hasFilters = Boolean(filters.search) || chips.length > 0;
  // Clears the filters but stays on the selected tab.
  const resetFilters = () => {
    state.setSearch("");
    router.replace(history ? "/alertes?vue=historique" : "/alertes", { scroll: false });
  };

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Alertes"
        description={
          history
            ? "Les alertes résolues : quand elles se sont ouvertes, et comment elles ont été levées."
            : count === undefined
              ? "Les produits en rupture ou sous leur seuil minimal, à traiter en priorité."
              : count === 0 && !hasFilters
                ? "Aucune alerte ouverte : tous les produits sont au-dessus de leur seuil."
                : `${countLabel(count, "alerte", "ouverte", true)}. Une alerte de stock se résout d'elle-même dès que le stock repasse au-dessus du seuil.`
        }
      />
      <Tabs
        className="gap-6"
        value={history ? "historique" : "ouvertes"}
        onValueChange={(value) =>
          state.update({ vue: value === "historique" ? "historique" : null, tri: null })
        }
      >
        <TabsList>
          <TabsTrigger value="ouvertes">
            {openCount ? `Ouvertes (${openCount})` : "Ouvertes"}
          </TabsTrigger>
          <TabsTrigger value="historique">Historique</TabsTrigger>
        </TabsList>
        <TabsContent value={history ? "historique" : "ouvertes"}>
          <DataTable
            label={history ? "Alertes résolues" : "Alertes ouvertes"}
            columns={columns}
            data={query.data?.results ?? []}
            getRowId={(alert) => String(alert.id)}
            rowCount={count ?? 0}
            pagination={state.pagination}
            onPaginationChange={state.onPaginationChange}
            sorting={state.sorting}
            onSortingChange={state.onSortingChange}
            isLoading={query.isPending}
            isError={query.isError}
            onRetry={() => void query.refetch()}
            emptyState={
              hasFilters ? (
                <EmptyState
                  icon={BellRing}
                  title="Aucune alerte pour ces critères"
                  description="Élargissez la période, modifiez la recherche ou retirez des filtres."
                  action={
                    <Button variant="outline" onClick={resetFilters}>
                      Réinitialiser les filtres
                    </Button>
                  }
                />
              ) : history ? (
                <EmptyState
                  icon={BellRing}
                  title="Aucune alerte résolue"
                  description="Les alertes levées par une entrée de stock ou clôturées apparaîtront ici."
                />
              ) : (
                <EmptyState
                  icon={CheckCircle2}
                  title="Aucune alerte ouverte"
                  description="Tous les produits actifs sont au-dessus de leur seuil minimal."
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
                      title="Type"
                      options={TYPE_OPTIONS}
                      selected={types}
                      onSelectedChange={(values) => state.setAll("type", values)}
                    />
                    <PeriodFilter
                      title="Ouverte le"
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
      <CreateOrderFromRecommendation id={ordering} onClose={closeOrdering} />
      <ConfirmDialog
        open={resolving !== null}
        onClose={() => setResolving(null)}
        title="Clôturer l'alerte"
        description={
          <>
            L&apos;alerte « {resolving?.message} » sur {resolving?.product.name} passera dans
            l&apos;historique, à votre nom.
          </>
        }
        confirmLabel="Clôturer l'alerte"
        onConfirm={async () => {
          if (!resolving) return;
          try {
            await resolve.mutateAsync(resolving.id);
            toast.success("Alerte clôturée", { description: resolving.product.name });
          } catch (error) {
            toast.error("Clôture impossible", { description: messageOf(error) });
          }
        }}
      />
    </div>
  );
}
