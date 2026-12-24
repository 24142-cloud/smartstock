"use client";

import type { ColumnDef } from "@tanstack/react-table";
import { ArrowDownToLine, ArrowUpFromLine, SlidersHorizontal, type LucideIcon } from "lucide-react";
import Link from "next/link";

import { DataTableColumnHeader } from "@/components/data-table/column-header";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { EMPTY, formatDateTime, formatQuantity } from "@/lib/format";

import { MOVEMENT_TYPES, type Movement, type MovementType } from "./api";

/** Table columns → the API's `ordering` fields. */
export const MOVEMENT_SORTABLE: Record<string, string> = {
  occurred_at: "occurred_at",
  quantity: "quantity",
};

const TYPE_ICONS: Record<MovementType, LucideIcon> = {
  IN: ArrowDownToLine,
  OUT: ArrowUpFromLine,
  ADJUSTMENT: SlidersHorizontal,
};

/** A movement entered more than 5 minutes after it happened shows when it was entered. */
const LATE_ENTRY_MS = 5 * 60_000;

/** « +25 », « −8 »: the change of stock, signed (a real minus sign). */
export function signedQuantity(movement: Movement): string {
  const delta = movement.movement_type === "OUT" ? -movement.quantity : movement.quantity;
  return `${delta > 0 ? "+" : "−"}${formatQuantity(Math.abs(delta))}`;
}

/** The type as an icon and a label (a movement type is not a status: no colored pill). */
export function MovementTypeLabel({ movement }: { movement: Movement }) {
  const Icon = TYPE_ICONS[movement.movement_type];
  return (
    <div className="flex items-center gap-2">
      <span
        className="flex size-7 shrink-0 items-center justify-center rounded-full bg-muted text-foreground"
        aria-hidden
      >
        <Icon className="size-3.5" strokeWidth={1.75} />
      </span>
      <div className="min-w-0 leading-tight">
        <p className="font-medium">{MOVEMENT_TYPES[movement.movement_type]}</p>
        {movement.reason_display ? (
          <p className="truncate text-xs text-muted-foreground">{movement.reason_display}</p>
        ) : null}
      </div>
    </div>
  );
}

/** The columns of a movement history; `withProduct: false` on a product's own page. */
export function movementColumns({ withProduct }: { withProduct: boolean }): ColumnDef<Movement>[] {
  const columns: ColumnDef<Movement>[] = [
    {
      id: "occurred_at",
      accessorKey: "occurred_at",
      header: ({ column }) => <DataTableColumnHeader column={column} title="Date" />,
      cell: ({ row }) => {
        const movement = row.original;
        const late =
          Date.parse(movement.created_at) - Date.parse(movement.occurred_at) > LATE_ENTRY_MS;
        return (
          <div className="leading-tight whitespace-nowrap tabular-nums">
            <p>{formatDateTime(movement.occurred_at)}</p>
            {late ? (
              <p className="text-xs text-muted-foreground">
                saisi le {formatDateTime(movement.created_at)}
              </p>
            ) : null}
          </div>
        );
      },
      enableHiding: false,
      meta: { label: "Date de l'opération", className: "w-40" },
    },
    {
      id: "type",
      accessorKey: "movement_type",
      header: "Type",
      enableSorting: false,
      cell: ({ row }) => <MovementTypeLabel movement={row.original} />,
      meta: { label: "Type et motif" },
    },
  ];
  if (withProduct) {
    columns.push({
      id: "product",
      accessorFn: (movement) => movement.product.name,
      header: "Produit",
      enableSorting: false,
      enableHiding: false,
      cell: ({ row }) => (
        <div className="max-w-60 min-w-0 leading-tight">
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
    });
  }
  columns.push(
    {
      id: "quantity",
      accessorKey: "quantity",
      header: ({ column }) => <DataTableColumnHeader column={column} title="Quantité" />,
      cell: ({ row }) => <span className="font-medium">{signedQuantity(row.original)}</span>,
      meta: { label: "Quantité", align: "right" },
    },
    {
      id: "quantity_after",
      accessorKey: "quantity_after",
      header: "Stock après",
      enableSorting: false,
      cell: ({ row }) => formatQuantity(row.original.quantity_after),
      meta: { label: "Stock après l'opération", align: "right" },
    },
    {
      id: "supplier",
      accessorFn: (movement) => movement.supplier?.name ?? "",
      header: "Fournisseur",
      enableSorting: false,
      cell: ({ row }) =>
        row.original.supplier ? (
          <span className="block max-w-40 truncate">{row.original.supplier.name}</span>
        ) : (
          <span className="text-muted-foreground">{EMPTY}</span>
        ),
      meta: { label: "Fournisseur", priority: "low" },
    },
    {
      id: "created_by",
      accessorFn: (movement) => movement.created_by.full_name,
      header: "Saisi par",
      enableSorting: false,
      cell: ({ row }) => (
        <span className="block max-w-36 truncate">{row.original.created_by.full_name}</span>
      ),
      meta: { label: "Saisi par" },
    },
    {
      id: "comment",
      accessorKey: "comment",
      header: "Commentaire",
      enableSorting: false,
      cell: ({ row }) =>
        row.original.comment ? (
          <Tooltip>
            <TooltipTrigger asChild>
              <span className="block max-w-52 truncate text-muted-foreground" tabIndex={0}>
                {row.original.comment}
              </span>
            </TooltipTrigger>
            <TooltipContent className="max-w-80 whitespace-pre-line">
              {row.original.comment}
            </TooltipContent>
          </Tooltip>
        ) : (
          <span className="text-muted-foreground">{EMPTY}</span>
        ),
      meta: { label: "Commentaire", priority: "low" },
    },
  );
  return columns;
}
