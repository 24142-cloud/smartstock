"use client";

import type { ColumnDef } from "@tanstack/react-table";
import { Archive, Download, Loader2, PackageSearch, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { DataTableColumnHeader } from "@/components/data-table/column-header";
import { DataTable } from "@/components/data-table/data-table";
import { DataTableFacetedFilter } from "@/components/data-table/faceted-filter";
import { DataTableRowActions, type RowAction } from "@/components/data-table/row-actions";
import { DataTableToolbar, ToolbarLabel, type FilterChip } from "@/components/data-table/toolbar";
import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/states/empty-state";
import { STOCK_STATUS, StockStatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { ABC_OPTIONS, ClassCell, XYZ_OPTIONS } from "@/features/analytics/classes";
import { idsFrom, useTableUrlState } from "@/hooks/use-table-url-state";
import { messageOf } from "@/lib/api/client";
import { downloadFile } from "@/lib/csv";
import { useSession } from "@/lib/auth/session";
import { countLabel, formatCurrency, formatQuantity, formatWholeCurrency } from "@/lib/format";

import {
  fetchAllPages,
  loadProducts,
  useCategoryOptions,
  useProducts,
  useSupplierOptions,
  type ProductFilters,
  type ProductListItem,
} from "./api";
import { ArchiveProductDialog, useRestore } from "./catalog-dialogs";
import { productsToCsv } from "./products-csv";

/** Table columns → the API's `ordering` fields. */
const SORTABLE: Record<string, string> = {
  reference: "reference",
  name: "name",
  quantity: "quantity",
  unit_price: "unit_price",
  value: "stock_value",
};
const STATUS_OPTIONS = (["out", "low", "ok"] as const).map((value) => ({
  value,
  label: STOCK_STATUS[value].label,
}));

/** « Produits »: the catalog with its stock, filters, search and CSV export. */
export function ProductsView() {
  const router = useRouter();
  const isAdmin = useSession().role === "ADMIN";
  const state = useTableUrlState(SORTABLE);
  const categories = useCategoryOptions();
  const suppliers = useSupplierOptions();
  const restore = useRestore();
  const [archiving, setArchiving] = useState<ProductListItem | null>(null);
  const [exporting, setExporting] = useState(false);

  const categoryIds = state.getAll("categorie");
  const supplierIds = state.getAll("fournisseur");
  const statuses = state.getAll("etat");
  const abcClasses = state.getAll("abc");
  const xyzClasses = state.getAll("xyz");
  const archived = state.params.get("archives") === "1";

  const filters: ProductFilters = {
    search: state.query,
    category: idsFrom(categoryIds),
    supplier: idsFrom(supplierIds),
    stock_status: statuses.length > 0 ? statuses.join(",") : undefined,
    abc_class: abcClasses.length > 0 ? abcClasses : undefined,
    xyz_class: xyzClasses.length > 0 ? xyzClasses : undefined,
    is_active: archived ? false : undefined,
    ordering: state.ordering,
    page: state.page,
    page_size: state.pageSize,
  };
  const query = useProducts(filters);

  const categoryOptions = (categories.data ?? []).map((category) => ({
    value: String(category.id),
    label: category.name,
    count: category.product_count,
  }));
  const supplierOptions = (suppliers.data ?? []).map((supplier) => ({
    value: String(supplier.id),
    label: supplier.name,
    count: supplier.product_count,
  }));
  const labelOf = (options: { value: string; label: string }[], value: string) =>
    options.find((option) => option.value === value)?.label ?? value;

  const chips: FilterChip[] = [
    ...categoryIds.map((value) => ({
      id: `categorie-${value}`,
      label: labelOf(categoryOptions, value),
      onRemove: () =>
        state.setAll(
          "categorie",
          categoryIds.filter((id) => id !== value),
        ),
    })),
    ...supplierIds.map((value) => ({
      id: `fournisseur-${value}`,
      label: labelOf(supplierOptions, value),
      onRemove: () =>
        state.setAll(
          "fournisseur",
          supplierIds.filter((id) => id !== value),
        ),
    })),
    ...statuses.map((value) => ({
      id: `etat-${value}`,
      label: labelOf(STATUS_OPTIONS, value),
      onRemove: () =>
        state.setAll(
          "etat",
          statuses.filter((status) => status !== value),
        ),
    })),
    ...abcClasses.map((value) => ({
      id: `abc-${value}`,
      label: `Classe ${value}`,
      onRemove: () =>
        state.setAll(
          "abc",
          abcClasses.filter((other) => other !== value),
        ),
    })),
    ...xyzClasses.map((value) => ({
      id: `xyz-${value}`,
      label: `Classe ${value}`,
      onRemove: () =>
        state.setAll(
          "xyz",
          xyzClasses.filter((other) => other !== value),
        ),
    })),
    ...(archived
      ? [
          {
            id: "archives",
            label: "Produits archivés",
            onRemove: () => state.update({ archives: null }),
          },
        ]
      : []),
  ];

  const exportCsv = async () => {
    setExporting(true);
    try {
      const products = await fetchAllPages((page) =>
        loadProducts({ ...filters, page, page_size: 100 }),
      );
      const day = new Date().toISOString().slice(0, 10);
      downloadFile(productsToCsv(products), `produits-${day}.csv`, "text/csv;charset=utf-8");
      toast.success("Export prêt", {
        description: `${formatQuantity(products.length)} ${products.length > 1 ? "produits" : "produit"} dans le fichier CSV.`,
      });
    } catch (error) {
      toast.error("Export impossible", { description: messageOf(error) });
    } finally {
      setExporting(false);
    }
  };

  const columns = useMemo<ColumnDef<ProductListItem>[]>(
    () => [
      {
        id: "reference",
        accessorKey: "reference",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Référence" />,
        cell: ({ row }) => (
          <span className="font-mono text-xs text-muted-foreground">{row.original.reference}</span>
        ),
        meta: { label: "Référence", className: "w-28" },
      },
      {
        id: "name",
        accessorKey: "name",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Produit" />,
        cell: ({ row }) => (
          <div className="max-w-64 min-w-0">
            <Tooltip>
              <TooltipTrigger asChild>
                <Link
                  href={`/produits/${row.original.id}`}
                  className="block truncate font-medium hover:underline"
                >
                  {row.original.name}
                </Link>
              </TooltipTrigger>
              <TooltipContent>{row.original.name}</TooltipContent>
            </Tooltip>
            <p className="truncate text-xs text-muted-foreground">{row.original.category.name}</p>
          </div>
        ),
        enableHiding: false,
        meta: { label: "Produit" },
      },
      {
        id: "supplier",
        accessorFn: (product) => product.supplier.name,
        header: "Fournisseur",
        enableSorting: false,
        cell: ({ row }) => (
          <span className="block max-w-44 truncate text-muted-foreground">
            {row.original.supplier.name}
          </span>
        ),
        meta: { label: "Fournisseur", priority: "low" },
      },
      {
        id: "status",
        accessorKey: "stock_status",
        header: "État",
        enableSorting: false,
        cell: ({ row }) => <StockStatusBadge status={row.original.stock_status} />,
        meta: { label: "État du stock" },
      },
      {
        id: "quantity",
        accessorKey: "quantity",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Stock" />,
        cell: ({ row }) => (
          <div className="leading-tight">
            <p className="font-medium">{formatQuantity(row.original.quantity)}</p>
            <p className="text-xs text-muted-foreground">
              seuil {formatQuantity(row.original.min_threshold)}
            </p>
          </div>
        ),
        meta: { label: "Stock et seuil", align: "right" },
      },
      {
        id: "unit_price",
        accessorKey: "unit_price",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Prix unitaire" />,
        cell: ({ row }) => formatCurrency(row.original.unit_price),
        meta: { label: "Prix unitaire", align: "right" },
      },
      {
        id: "value",
        accessorKey: "stock_value",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Valeur" />,
        cell: ({ row }) => formatWholeCurrency(row.original.stock_value),
        meta: { label: "Valeur du stock", align: "right", priority: "low" },
      },
      {
        id: "class",
        header: "Classe",
        enableSorting: false,
        cell: ({ row }) => <ClassCell abc={row.original.abc_class} xyz={row.original.xyz_class} />,
        meta: { label: "Classe ABC/XYZ", className: "w-20" },
      },
      {
        id: "actions",
        enableHiding: false,
        enableSorting: false,
        header: () => <span className="sr-only">Actions</span>,
        cell: ({ row }) => {
          const product = row.original;
          const actions: RowAction[] = [
            { label: "Voir la fiche", onSelect: () => router.push(`/produits/${product.id}`) },
          ];
          if (isAdmin) {
            actions.push({
              label: "Modifier",
              onSelect: () => router.push(`/produits/${product.id}/modifier`),
            });
            actions.push(
              product.is_active
                ? {
                    label: "Archiver",
                    destructive: true,
                    separated: true,
                    onSelect: () => setArchiving(product),
                  }
                : {
                    label: "Restaurer",
                    separated: true,
                    onSelect: () => void restore("product", product),
                  },
            );
          }
          return <DataTableRowActions label={product.name} actions={actions} />;
        },
        meta: { pin: "right", className: "w-12" },
      },
    ],
    [isAdmin, restore, router],
  );

  const count = query.data?.count;
  const hasFilters = Boolean(filters.search) || chips.length > 0;
  const newProduct = isAdmin ? (
    <Button asChild>
      <Link href="/produits/nouveau">
        <Plus strokeWidth={1.5} aria-hidden />
        Nouveau produit
      </Link>
    </Button>
  ) : null;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Produits"
        description={
          count === undefined
            ? "Le catalogue, le stock disponible et son état."
            : `${countLabel(count, "produit", archived ? "archivé" : "")}${hasFilters && !archived && count > 0 ? " correspondant aux filtres" : ""}.`
        }
        actions={newProduct}
      />
      <DataTable
        label="Produits"
        columns={columns}
        data={query.data?.results ?? []}
        getRowId={(product) => String(product.id)}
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
              icon={PackageSearch}
              title={
                archived && chips.length === 1 && !filters.search
                  ? "Aucun produit archivé"
                  : "Aucun produit ne correspond à ces critères"
              }
              description="Modifiez la recherche ou retirez des filtres."
              action={
                <Button variant="outline" onClick={state.reset}>
                  Réinitialiser les filtres
                </Button>
              }
            />
          ) : (
            <EmptyState
              icon={PackageSearch}
              title="Aucun produit pour l'instant"
              description={
                isAdmin
                  ? "Ajoutez les produits que vous stockez pour suivre leurs quantités."
                  : "Un administrateur ajoute les produits du catalogue ; ils apparaîtront ici."
              }
              action={
                isAdmin ? (
                  <Button variant="outline" asChild>
                    <Link href="/produits/nouveau">
                      <Plus strokeWidth={1.5} aria-hidden />
                      Nouveau produit
                    </Link>
                  </Button>
                ) : undefined
              }
            />
          )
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
                  title="Catégorie"
                  options={categoryOptions}
                  selected={categoryIds}
                  onSelectedChange={(values) => state.setAll("categorie", values)}
                />
                <DataTableFacetedFilter
                  title="Fournisseur"
                  options={supplierOptions}
                  selected={supplierIds}
                  onSelectedChange={(values) => state.setAll("fournisseur", values)}
                />
                <DataTableFacetedFilter
                  title="État du stock"
                  options={STATUS_OPTIONS}
                  selected={statuses}
                  onSelectedChange={(values) => state.setAll("etat", values)}
                />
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
                <Button
                  variant={archived ? "secondary" : "outline"}
                  aria-pressed={archived}
                  onClick={() => state.update({ archives: archived ? null : "1" })}
                >
                  <Archive className="text-muted-foreground" strokeWidth={1.5} aria-hidden />
                  Archivés
                </Button>
              </>
            }
            actions={
              <Button
                variant="outline"
                onClick={() => void exportCsv()}
                disabled={exporting || !count}
              >
                {exporting ? (
                  <Loader2 className="animate-spin" aria-hidden />
                ) : (
                  <Download strokeWidth={1.5} aria-hidden />
                )}
                <ToolbarLabel>Exporter</ToolbarLabel>
              </Button>
            }
          />
        )}
      />
      <ArchiveProductDialog product={archiving} onClose={() => setArchiving(null)} />
    </div>
  );
}
