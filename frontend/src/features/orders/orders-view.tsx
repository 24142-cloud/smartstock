"use client";

import { ClipboardList, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo } from "react";

import { DataTable } from "@/components/data-table/data-table";
import { DataTableFacetedFilter } from "@/components/data-table/faceted-filter";
import { PeriodFilter, periodLabel } from "@/components/data-table/period-filter";
import { DataTableToolbar, type FilterChip } from "@/components/data-table/toolbar";
import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/states/empty-state";
import { ORDER_STATUS, type OrderStatus } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { useProductOptions, useSupplierOptions } from "@/features/catalog/api";
import { idsFrom, useTableUrlState } from "@/hooks/use-table-url-state";
import { countLabel } from "@/lib/format";

import { useOrders, type OrderFilters } from "./api";
import { ORDER_SORTABLE, orderColumns } from "./order-columns";

const STATUS_OPTIONS = (Object.keys(ORDER_STATUS) as OrderStatus[]).map((value) => ({
  value,
  label: ORDER_STATUS[value].label,
}));
const LATE_OPTIONS = [{ value: "oui", label: "En retard" }];
const DAY = /^\d{4}-\d{2}-\d{2}$/;

type Option = { value: string; label: string };

/** « Commandes »: every purchase order, filtered by status, supplier, product and period. */
export function OrdersView() {
  const router = useRouter();
  const state = useTableUrlState(ORDER_SORTABLE);
  const suppliers = useSupplierOptions();
  const products = useProductOptions();

  const statuses = state.getAll("statut");
  const supplierIds = state.getAll("fournisseur");
  const productIds = state.getAll("produit");
  const late = state.getAll("retard");
  const from = state.params.get("du") ?? undefined;
  const to = state.params.get("au") ?? undefined;
  const period = {
    from: from && DAY.test(from) ? from : undefined,
    to: to && DAY.test(to) ? to : undefined,
  };

  const filters: OrderFilters = {
    search: state.query,
    status: statuses.length > 0 ? statuses : undefined,
    supplier: idsFrom(supplierIds),
    product: idsFrom(productIds)?.map(String),
    overdue: late.includes("oui") ? true : undefined,
    date_from: period.from,
    date_to: period.to,
    ordering: state.ordering,
    page: state.page,
    page_size: state.pageSize,
  };
  const query = useOrders(filters);

  const supplierOptions: Option[] = (suppliers.data ?? []).map((supplier) => ({
    value: String(supplier.id),
    label: supplier.name,
  }));
  const productOptions: Option[] = (products.data ?? []).map((product) => ({
    value: String(product.id),
    label: product.name,
  }));
  const chipsOf = (key: string, values: string[], options: Option[]) =>
    values.map((value) => ({
      id: `${key}-${value}`,
      label: options.find((option) => option.value === value)?.label ?? value,
      onRemove: () =>
        state.setAll(
          key,
          values.filter((other) => other !== value),
        ),
    }));
  const periodText = periodLabel(period);
  const chips: FilterChip[] = [
    ...(periodText
      ? [{ id: "periode", label: periodText, onRemove: () => state.update({ du: null, au: null }) }]
      : []),
    ...chipsOf("statut", statuses, STATUS_OPTIONS),
    ...chipsOf("fournisseur", supplierIds, supplierOptions),
    ...chipsOf("produit", productIds, productOptions),
    ...chipsOf("retard", late, LATE_OPTIONS),
  ];

  const columns = useMemo(
    () =>
      orderColumns({
        onOpen: (order) => router.push(`/commandes/${order.id}`),
        onReceive: (order) => router.push(`/commandes/${order.id}?reception=1`),
        onEdit: (order) => router.push(`/commandes/${order.id}/modifier`),
      }),
    [router],
  );
  const count = query.data?.count;
  const hasFilters = Boolean(filters.search) || chips.length > 0;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Commandes"
        description={
          count === undefined
            ? "Les commandes passées aux fournisseurs, de la plus récente à la plus ancienne."
            : `${countLabel(count, "commande", "", true)}${hasFilters && count > 0 ? " correspondant aux filtres" : ""}.`
        }
        actions={
          <Button asChild>
            <Link href="/commandes/nouveau">
              <Plus strokeWidth={1.5} aria-hidden />
              Nouvelle commande
            </Link>
          </Button>
        }
      />
      <DataTable
        label="Commandes fournisseurs"
        columns={columns}
        data={query.data?.results ?? []}
        getRowId={(order) => String(order.id)}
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
              icon={ClipboardList}
              title="Aucune commande pour ces critères"
              description="Élargissez la période, modifiez la recherche ou retirez des filtres."
              action={
                <Button variant="outline" onClick={state.reset}>
                  Réinitialiser les filtres
                </Button>
              }
            />
          ) : (
            <EmptyState
              icon={ClipboardList}
              title="Aucune commande pour l'instant"
              description="Créez une commande pour un fournisseur : ses quantités en attente apparaîtront sur chaque produit."
              action={
                <Button variant="outline" asChild>
                  <Link href="/commandes/nouveau">
                    <Plus strokeWidth={1.5} aria-hidden />
                    Créer une commande
                  </Link>
                </Button>
              }
            />
          )
        }
        toolbar={(table) => (
          <DataTableToolbar
            table={table}
            search={state.search}
            onSearchChange={state.setSearch}
            searchPlaceholder="Numéro, produit ou référence…"
            chips={chips}
            onReset={state.reset}
            filters={
              <>
                <PeriodFilter
                  value={period}
                  onValueChange={(next) =>
                    state.update({ du: next.from ?? null, au: next.to ?? null })
                  }
                />
                <DataTableFacetedFilter
                  title="État"
                  options={STATUS_OPTIONS}
                  selected={statuses}
                  onSelectedChange={(values) => state.setAll("statut", values)}
                />
                <DataTableFacetedFilter
                  title="Fournisseur"
                  options={supplierOptions}
                  selected={supplierIds}
                  onSelectedChange={(values) => state.setAll("fournisseur", values)}
                />
                <DataTableFacetedFilter
                  title="Produit"
                  options={productOptions}
                  selected={productIds}
                  onSelectedChange={(values) => state.setAll("produit", values)}
                />
                <DataTableFacetedFilter
                  title="Livraison"
                  options={LATE_OPTIONS}
                  selected={late}
                  onSelectedChange={(values) => state.setAll("retard", values)}
                />
              </>
            }
          />
        )}
      />
    </div>
  );
}
