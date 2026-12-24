"use client";

import type { ColumnDef } from "@tanstack/react-table";
import Link from "next/link";

import { DataTableColumnHeader } from "@/components/data-table/column-header";
import { DataTableRowActions, type RowAction } from "@/components/data-table/row-actions";
import { ORDER_STATUS, OrderStatusBadge, type OrderStatus } from "@/components/status-badge";
import { Progress } from "@/components/ui/progress";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { EMPTY, formatDate, formatQuantity, formatWholeCurrency } from "@/lib/format";
import { cn } from "@/lib/utils";

import { isOpen, type PurchaseOrder } from "./api";

/** Table columns → the API's `ordering` fields. */
/** Options of the « État » filters. */
export const ORDER_STATUS_OPTIONS = (Object.keys(ORDER_STATUS) as OrderStatus[]).map((value) => ({
  value,
  label: ORDER_STATUS[value].label,
}));

export const ORDER_SORTABLE: Record<string, string> = {
  ordered_at: "ordered_at",
  expected_at: "expected_at",
  total_cost: "total_cost",
};

/** Share of the ordered units already received, 0–100. */
export const receivedPercent = (received: number, total: number) =>
  total > 0 ? Math.round((received / total) * 100) : 0;

/** « 120 / 260 » with a thin bar: how much of the order has arrived. */
export function ReceptionProgress({
  received,
  total,
  className,
}: {
  received: number;
  total: number;
  className?: string;
}) {
  const percent = receivedPercent(received, total);
  return (
    <div className={cn("flex w-24 flex-col gap-1.5", className)}>
      <span className="text-xs tabular-nums">
        <span className="font-medium">{formatQuantity(received)}</span>
        <span className="text-muted-foreground"> / {formatQuantity(total)}</span>
      </span>
      <Progress
        value={percent}
        aria-label={`Reçu : ${formatQuantity(received)} sur ${formatQuantity(total)} unités`}
        className="h-1.5"
      />
    </div>
  );
}

/** The expected delivery date; in red with « En retard » once it has passed. */
export function ExpectedDate({ order }: { order: PurchaseOrder }) {
  if (!order.expected_at) return <span className="text-muted-foreground">{EMPTY}</span>;
  return (
    <div className="leading-tight whitespace-nowrap tabular-nums">
      <p className={cn(order.is_overdue && "font-medium text-destructive")}>
        {formatDate(order.expected_at)}
      </p>
      {order.is_overdue ? <p className="text-xs text-destructive">En retard</p> : null}
    </div>
  );
}

export function orderColumns({
  onOpen,
  onReceive,
  onEdit,
}: {
  onOpen: (order: PurchaseOrder) => void;
  onReceive: (order: PurchaseOrder) => void;
  onEdit: (order: PurchaseOrder) => void;
}): ColumnDef<PurchaseOrder>[] {
  return [
    {
      id: "number",
      accessorKey: "number",
      header: "Numéro",
      enableSorting: false,
      enableHiding: false,
      cell: ({ row }) => (
        <Link
          href={`/commandes/${row.original.id}`}
          className="font-mono text-xs font-medium whitespace-nowrap hover:underline"
        >
          {row.original.number}
        </Link>
      ),
      meta: { label: "Numéro", className: "w-36" },
    },
    {
      id: "supplier",
      accessorFn: (order) => order.supplier.name,
      header: "Fournisseur",
      enableSorting: false,
      cell: ({ row }) => (
        <Tooltip>
          <TooltipTrigger asChild>
            <span className="block max-w-36 truncate font-medium" tabIndex={0}>
              {row.original.supplier.name}
            </span>
          </TooltipTrigger>
          <TooltipContent>{row.original.supplier.name}</TooltipContent>
        </Tooltip>
      ),
      meta: { label: "Fournisseur" },
    },
    {
      id: "status",
      accessorKey: "status",
      header: "État",
      enableSorting: false,
      cell: ({ row }) => <OrderStatusBadge status={row.original.status} />,
      meta: { label: "État" },
    },
    {
      id: "lines_count",
      accessorKey: "lines_count",
      header: "Lignes",
      enableSorting: false,
      cell: ({ row }) => formatQuantity(row.original.lines_count),
      meta: { label: "Nombre de lignes", align: "right", priority: "low" },
    },
    {
      id: "reception",
      accessorKey: "received_qty",
      header: "Réception",
      enableSorting: false,
      cell: ({ row }) =>
        row.original.status === "CANCELLED" && row.original.received_qty === 0 ? (
          <span className="text-muted-foreground">{EMPTY}</span>
        ) : (
          <ReceptionProgress received={row.original.received_qty} total={row.original.total_qty} />
        ),
      meta: { label: "Reçu / commandé" },
    },
    {
      id: "total_cost",
      accessorKey: "total_cost",
      header: ({ column }) => <DataTableColumnHeader column={column} title="Total" />,
      cell: ({ row }) => (
        <span className="whitespace-nowrap">{formatWholeCurrency(row.original.total_cost)}</span>
      ),
      meta: { label: "Total", align: "right" },
    },
    {
      id: "ordered_at",
      accessorKey: "ordered_at",
      header: ({ column }) => <DataTableColumnHeader column={column} title="Commande" />,
      cell: ({ row }) => (
        <span className="whitespace-nowrap">{formatDate(row.original.ordered_at)}</span>
      ),
      meta: { label: "Date de commande" },
    },
    {
      id: "expected_at",
      accessorKey: "expected_at",
      header: ({ column }) => <DataTableColumnHeader column={column} title="Livraison" />,
      cell: ({ row }) => <ExpectedDate order={row.original} />,
      meta: { label: "Livraison prévue" },
    },
    {
      id: "actions",
      enableHiding: false,
      enableSorting: false,
      header: () => <span className="sr-only">Actions</span>,
      cell: ({ row }) => {
        const order = row.original;
        const actions: RowAction[] = [{ label: "Voir la commande", onSelect: () => onOpen(order) }];
        if (isOpen(order.status)) {
          actions.push({ label: "Réceptionner", onSelect: () => onReceive(order) });
        }
        if (order.status === "PENDING") {
          actions.push({ label: "Modifier", onSelect: () => onEdit(order) });
        }
        return (
          <DataTableRowActions
            label={`Commande ${order.number} · ${order.supplier.name}`}
            actions={actions}
          />
        );
      },
      meta: { pin: "right", className: "w-12" },
    },
  ];
}
