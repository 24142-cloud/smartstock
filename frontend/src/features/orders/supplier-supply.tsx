"use client";

import type { ColumnDef, PaginationState } from "@tanstack/react-table";
import { Truck } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { DataTable } from "@/components/data-table/data-table";
import { GroupedList, GroupedListItem } from "@/components/grouped-list";
import { EmptyState } from "@/components/states/empty-state";
import { ErrorState } from "@/components/states/error-state";
import { OrderStatusBadge, ValuePill } from "@/components/status-badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  EMPTY,
  formatCurrency,
  formatDateTime,
  formatLongDate,
  formatNumber,
  formatPercent,
  formatQuantity,
  formatWholeCurrency,
} from "@/lib/format";

import { useLeadTimeStats, useSupplyHistory, type LeadTimeStats, type SupplyEntry } from "./api";

/** 8.04 → « 8 j », 7.5 → « 7,5 j » (one decimal at most). */
const days = (value: number) => `${formatNumber(Math.round(value * 10) / 10)}\u00a0j`;

/** « 8 j ± 3 j », or « 8 j » for a single delivery. */
export function measuredLabel(stats: LeadTimeStats): string | null {
  const { mean_days: mean, std_days: std, sample_size: count } = stats.measured;
  if (mean === null || count === 0) return null;
  return count > 1 && std !== null ? `${days(mean)} ± ${days(std)}` : days(mean);
}

/** The supplier's measured delivery delay, as the replenishment uses it. */
export function LeadTimePanel({ supplierId }: { supplierId: number }) {
  const query = useLeadTimeStats(supplierId);
  if (query.isPending) {
    return (
      <div className="space-y-2" aria-busy="true">
        <Skeleton className="ml-4 h-4 w-40" />
        <Skeleton className="h-80 rounded-xl" />
      </div>
    );
  }
  if (query.isError) {
    return (
      <div className="rounded-xl bg-card shadow-card">
        <ErrorState onRetry={() => void query.refetch()} />
      </div>
    );
  }
  const stats = query.data;
  const measured = measuredLabel(stats);
  const count = stats.measured.sample_size;
  const pendingHref = `/commandes?fournisseur=${supplierId}&statut=PENDING&statut=PARTIALLY_RECEIVED`;
  return (
    <GroupedList
      title="Délai de livraison"
      footer={`Mesuré de la commande à sa réception complète, sur les commandes reçues depuis le ${formatLongDate(stats.period_start)}.`}
    >
      <GroupedListItem
        label="Délai mesuré"
        description={
          count > 0
            ? `Moyenne ± écart type sur ${formatQuantity(count)} ${count > 1 ? "livraisons" : "livraison"}.`
            : "Aucune commande reçue en entier sur la période."
        }
      >
        <span className="font-medium tabular-nums" data-testid="measured-lead-time">
          {measured ?? "Pas encore mesuré"}
        </span>
      </GroupedListItem>
      {count > 0 && stats.measured.min_days !== null && stats.measured.max_days !== null ? (
        <GroupedListItem label="Plus court, plus long">
          <span className="tabular-nums">
            {days(stats.measured.min_days)} – {days(stats.measured.max_days)}
          </span>
        </GroupedListItem>
      ) : null}
      <GroupedListItem
        label="Livrées à la date prévue"
        description="Commandes reçues au plus tard le jour de livraison prévu."
      >
        <span className="tabular-nums">
          {stats.on_time_rate === null ? EMPTY : formatPercent(stats.on_time_rate)}
        </span>
      </GroupedListItem>
      <GroupedListItem
        label="Délai retenu"
        description={
          stats.source === "HISTORY"
            ? "Le délai mesuré : assez de livraisons pour s'y fier."
            : `Le délai annoncé (${days(stats.declared_days)}) : moins de 3 livraisons mesurées.`
        }
      >
        <ValuePill>{days(stats.effective_days)}</ValuePill>
      </GroupedListItem>
      <GroupedListItem label="Commandes en cours">
        {stats.orders_pending > 0 ? (
          <Link href={pendingHref} className="text-link tabular-nums hover:underline">
            {formatQuantity(stats.orders_pending)}
          </Link>
        ) : (
          <span className="tabular-nums">Aucune</span>
        )}
      </GroupedListItem>
      <GroupedListItem label="Valeur reçue sur la période">
        <span className="tabular-nums">{formatWholeCurrency(stats.received_value)}</span>
      </GroupedListItem>
    </GroupedList>
  );
}

const SUPPLY_COLUMNS: ColumnDef<SupplyEntry>[] = [
  {
    id: "occurred_at",
    accessorKey: "occurred_at",
    header: "Date",
    enableSorting: false,
    enableHiding: false,
    cell: ({ row }) => (
      <span className="whitespace-nowrap tabular-nums">
        {formatDateTime(row.original.occurred_at)}
      </span>
    ),
    meta: { label: "Date", className: "w-40" },
  },
  {
    id: "product",
    accessorFn: (entry) => entry.product.name,
    header: "Produit",
    enableSorting: false,
    enableHiding: false,
    cell: ({ row }) => (
      <div className="max-w-56 min-w-0 leading-tight">
        <Link
          href={`/produits/${row.original.product.id}`}
          className="block truncate font-medium hover:underline"
        >
          {row.original.product.name}
        </Link>
        <p className="truncate font-mono text-xs text-muted-foreground">
          {row.original.product.reference}
        </p>
      </div>
    ),
    meta: { label: "Produit" },
  },
  {
    id: "quantity",
    accessorKey: "quantity",
    header: "Quantité",
    enableSorting: false,
    cell: ({ row }) => (
      <span className="font-medium">+{formatQuantity(row.original.quantity)}</span>
    ),
    meta: { label: "Quantité", align: "right" },
  },
  {
    id: "order",
    accessorFn: (entry) => entry.purchase_order?.number ?? "",
    header: "Commande",
    enableSorting: false,
    cell: ({ row }) => {
      const order = row.original.purchase_order;
      if (!order) return <span className="text-muted-foreground">Entrée directe</span>;
      return (
        <div className="flex items-center gap-2 whitespace-nowrap">
          <Link href={`/commandes/${order.id}`} className="font-mono text-xs hover:underline">
            {order.number}
          </Link>
          <OrderStatusBadge status={order.status} />
        </div>
      );
    },
    meta: { label: "Commande" },
  },
  {
    id: "total_cost",
    accessorKey: "total_cost",
    header: "Coût",
    enableSorting: false,
    cell: ({ row }) =>
      row.original.total_cost === null ? (
        <span className="text-muted-foreground">{EMPTY}</span>
      ) : (
        <div className="leading-tight whitespace-nowrap">
          <p>{formatCurrency(row.original.total_cost)}</p>
          <p className="text-xs text-muted-foreground">
            {formatCurrency(row.original.unit_cost)} l&apos;unité
          </p>
        </div>
      ),
    meta: { label: "Coût", align: "right" },
  },
  {
    id: "created_by",
    accessorFn: (entry) => entry.created_by.full_name,
    header: "Reçu par",
    enableSorting: false,
    cell: ({ row }) => (
      <span className="block max-w-36 truncate">{row.original.created_by.full_name}</span>
    ),
    meta: { label: "Reçu par", priority: "low" },
  },
];

/** Every entry received from the supplier, with its order when there is one. */
export function SupplyHistory({ supplierId }: { supplierId: number }) {
  const [pagination, setPagination] = useState<PaginationState>({ pageIndex: 0, pageSize: 10 });
  const query = useSupplyHistory(supplierId, {
    page: pagination.pageIndex + 1,
    page_size: pagination.pageSize,
  });
  return (
    <section className="space-y-2" aria-labelledby="supply-history">
      <h3 id="supply-history" className="px-4 text-[0.8125rem] text-muted-foreground">
        Historique d&apos;approvisionnement
      </h3>
      <DataTable
        label="Historique d'approvisionnement"
        columns={SUPPLY_COLUMNS}
        data={query.data?.results ?? []}
        getRowId={(entry) => String(entry.movement_id)}
        rowCount={query.data?.count ?? 0}
        pagination={pagination}
        onPaginationChange={setPagination}
        isLoading={query.isPending}
        isError={query.isError}
        onRetry={() => void query.refetch()}
        emptyState={
          <EmptyState
            icon={Truck}
            title="Aucune livraison reçue"
            description="Les réceptions de commandes et les entrées de stock de ce fournisseur apparaîtront ici."
          />
        }
      />
    </section>
  );
}
