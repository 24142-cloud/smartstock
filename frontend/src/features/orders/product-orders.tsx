"use client";

import type { PaginationState, SortingState } from "@tanstack/react-table";
import { ClipboardList, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import { DataTable } from "@/components/data-table/data-table";
import { DataTableFacetedFilter } from "@/components/data-table/faceted-filter";
import { EmptyState } from "@/components/states/empty-state";
import { Button } from "@/components/ui/button";
import type { ProductDetail } from "@/features/catalog/api";

import { useOrders } from "./api";
import { ORDER_SORTABLE, ORDER_STATUS_OPTIONS, orderColumns } from "./order-columns";

/** The « Commandes » tab of a product: the purchase orders with a line for it. */
export function ProductOrders({ product }: { product: ProductDetail }) {
  const router = useRouter();
  const [statuses, setStatuses] = useState<string[]>([]);
  const [pagination, setPagination] = useState<PaginationState>({ pageIndex: 0, pageSize: 10 });
  const [sorting, setSorting] = useState<SortingState>([]);
  const first = sorting[0];
  const query = useOrders({
    product: [String(product.id)],
    status: statuses.length > 0 ? statuses : undefined,
    ordering: first ? `${first.desc ? "-" : ""}${ORDER_SORTABLE[first.id]}` : undefined,
    page: pagination.pageIndex + 1,
    page_size: pagination.pageSize,
  });
  const columns = useMemo(
    () =>
      orderColumns({
        onOpen: (order) => router.push(`/commandes/${order.id}`),
        onReceive: (order) => router.push(`/commandes/${order.id}?reception=1`),
        onEdit: (order) => router.push(`/commandes/${order.id}/modifier`),
      }),
    [router],
  );
  const newOrderHref = `/commandes/nouveau?produit=${product.id}`;

  return (
    <DataTable
      label={`Commandes contenant ${product.name}`}
      columns={columns}
      data={query.data?.results ?? []}
      getRowId={(order) => String(order.id)}
      rowCount={query.data?.count ?? 0}
      pagination={pagination}
      onPaginationChange={setPagination}
      sorting={sorting}
      onSortingChange={setSorting}
      isLoading={query.isPending}
      isError={query.isError}
      onRetry={() => void query.refetch()}
      emptyState={
        statuses.length > 0 ? (
          <EmptyState
            icon={ClipboardList}
            title="Aucune commande dans cet état"
            description="Retirez le filtre pour voir toutes les commandes du produit."
            action={
              <Button variant="outline" onClick={() => setStatuses([])}>
                Retirer le filtre
              </Button>
            }
          />
        ) : (
          <EmptyState
            icon={ClipboardList}
            title="Aucune commande pour ce produit"
            description="Les commandes fournisseurs qui le contiennent apparaîtront ici."
            action={
              product.is_active ? (
                <Button variant="outline" asChild>
                  <Link href={newOrderHref}>
                    <Plus strokeWidth={1.5} aria-hidden />
                    Nouvelle commande
                  </Link>
                </Button>
              ) : undefined
            }
          />
        )
      }
      toolbar={() => (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border p-3">
          <DataTableFacetedFilter
            title="État"
            options={ORDER_STATUS_OPTIONS}
            selected={statuses}
            onSelectedChange={(values) => {
              setStatuses(values);
              setPagination((current) => ({ ...current, pageIndex: 0 }));
            }}
          />
          <div className="flex flex-wrap gap-2">
            <Button variant="ghost" asChild>
              <Link href={`/commandes?produit=${product.id}`}>Ouvrir dans les commandes</Link>
            </Button>
            {product.is_active ? (
              <Button variant="outline" asChild>
                <Link href={newOrderHref}>
                  <Plus strokeWidth={1.5} aria-hidden />
                  Nouvelle commande
                </Link>
              </Button>
            ) : null}
          </div>
        </div>
      )}
    />
  );
}
