"use client";

import type { ColumnDef, PaginationState } from "@tanstack/react-table";
import { Download, PackageSearch, Plus } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/page-header";
import {
  ClassBadge,
  STOCK_STATUS,
  StockStatusBadge,
  type StockStatus,
  ValuePill,
} from "@/components/status-badge";
import { DataTableColumnHeader } from "@/components/data-table/column-header";
import { DataTable } from "@/components/data-table/data-table";
import { DataTableFacetedFilter, type FilterOption } from "@/components/data-table/faceted-filter";
import { DataTableRowActions } from "@/components/data-table/row-actions";
import { DataTableToolbar, ToolbarLabel, type FilterChip } from "@/components/data-table/toolbar";
import { EmptyState } from "@/components/states/empty-state";
import { Term } from "@/components/term";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { formatCurrency, formatWholeCurrency, formatQuantity } from "@/lib/format";

import { CATEGORIES, PRODUCTS, SUPPLIERS, type SampleProduct } from "../_data/sample";
import { useDesign } from "./design-shell";

type Filters = { category: string[]; supplier: string[]; status: string[]; abc: string[] };
const NO_FILTERS: Filters = { category: [], supplier: [], status: [], abc: [] };
const STATUS_ORDER: Record<StockStatus, number> = { out: 0, low: 1, ok: 2 };

const options = (values: readonly string[], count: (value: string) => number): FilterOption[] =>
  values.map((value) => ({ value, label: value, count: count(value) }));

/** The product list page of the blueprint, on sample data. */
export function ProductsTable({
  state = "data",
  withHeader = true,
  initialPageSize = 25,
}: {
  state?: "data" | "loading" | "empty" | "error";
  withHeader?: boolean;
  initialPageSize?: number;
}) {
  const { openMovement } = useDesign();
  const [search, setSearch] = useState("");
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [pagination, setPagination] = useState<PaginationState>({
    pageIndex: 0,
    pageSize: initialPageSize,
  });
  const [archiving, setArchiving] = useState<SampleProduct | null>(null);

  const setFilter = (key: keyof Filters, values: string[]) => {
    setFilters((current) => ({ ...current, [key]: values }));
    setPagination((current) => ({ ...current, pageIndex: 0 }));
  };

  const rows = useMemo(() => {
    if (state === "empty") return [];
    const query = search.trim().toLowerCase();
    return PRODUCTS.filter(
      (product) =>
        (!query ||
          product.name.toLowerCase().includes(query) ||
          product.reference.toLowerCase().includes(query)) &&
        (filters.category.length === 0 || filters.category.includes(product.category)) &&
        (filters.supplier.length === 0 || filters.supplier.includes(product.supplier)) &&
        (filters.status.length === 0 || filters.status.includes(product.status)) &&
        (filters.abc.length === 0 || filters.abc.includes(product.abcXyz[0] ?? "")),
    );
  }, [filters, search, state]);

  const columns = useMemo<ColumnDef<SampleProduct>[]>(
    () => [
      {
        accessorKey: "reference",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Référence" />,
        cell: ({ row }) => (
          <span className="font-mono text-xs text-muted-foreground">{row.original.reference}</span>
        ),
        meta: { label: "Référence", className: "w-24" },
      },
      {
        accessorKey: "name",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Produit" />,
        cell: ({ row }) => (
          <div className="max-w-44 min-w-0 min-[1366px]:max-[1439px]:max-w-40">
            <Tooltip>
              <TooltipTrigger asChild>
                <p className="truncate font-medium">{row.original.name}</p>
              </TooltipTrigger>
              <TooltipContent>{row.original.name}</TooltipContent>
            </Tooltip>
            <p className="truncate text-xs text-muted-foreground">{row.original.category}</p>
          </div>
        ),
        enableHiding: false,
        meta: { label: "Produit" },
      },
      {
        accessorKey: "supplier",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Fournisseur" />,
        cell: ({ row }) => (
          <Tooltip>
            <TooltipTrigger asChild>
              <span className="block max-w-28 truncate text-muted-foreground min-[1366px]:max-[1439px]:max-w-24">
                {row.original.supplier}
              </span>
            </TooltipTrigger>
            <TooltipContent>{row.original.supplier}</TooltipContent>
          </Tooltip>
        ),
        meta: { label: "Fournisseur", priority: "low" },
      },
      {
        accessorKey: "status",
        header: ({ column }) => <DataTableColumnHeader column={column} title="État" />,
        cell: ({ row }) => <StockStatusBadge status={row.original.status} />,
        // Most urgent first: rupture, stock faible, en stock.
        sortingFn: (a, b) => STATUS_ORDER[a.original.status] - STATUS_ORDER[b.original.status],
        meta: { label: "État du stock" },
      },
      {
        accessorKey: "quantity",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Stock" />,
        cell: ({ row }) => (
          <div className="leading-tight">
            <p className="font-medium">{formatQuantity(row.original.quantity)}</p>
            <p className="text-xs text-muted-foreground">
              seuil {formatQuantity(row.original.minThreshold)}
            </p>
          </div>
        ),
        meta: { label: "Stock et seuil", align: "right" },
      },
      {
        accessorKey: "unitPrice",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Prix unitaire" />,
        cell: ({ row }) => formatCurrency(row.original.unitPrice),
        meta: { label: "Prix unitaire", align: "right" },
      },
      {
        id: "value",
        accessorFn: (product) => product.quantity * product.unitPrice,
        header: ({ column }) => <DataTableColumnHeader column={column} title="Valeur" />,
        cell: ({ getValue }) => formatWholeCurrency(getValue<number>()),
        meta: { label: "Valeur", align: "right", priority: "low" },
      },
      {
        accessorKey: "abcXyz",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Classe" />,
        cell: ({ row }) => <ClassBadge value={row.original.abcXyz} />,
        meta: { label: "Classe" },
      },
      {
        accessorKey: "coverDays",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Couverture" />,
        cell: ({ row }) =>
          row.original.coverDays === null ? (
            "—"
          ) : (
            <ValuePill>{formatQuantity(row.original.coverDays, "j")}</ValuePill>
          ),
        sortUndefined: "last",
        meta: { label: "Couverture (jours)", align: "right" },
      },
      {
        id: "actions",
        enableHiding: false,
        enableSorting: false,
        cell: ({ row }) => (
          <DataTableRowActions
            label={row.original.name}
            actions={[
              {
                label: "Voir la fiche",
                onSelect: () => toast.info(`Exemple : ouvre la fiche de ${row.original.name}.`),
              },
              {
                label: "Enregistrer une entrée",
                onSelect: () => openMovement("IN", row.original.id),
              },
              {
                label: "Enregistrer une sortie",
                onSelect: () => openMovement("OUT", row.original.id),
              },
              {
                label: "Archiver",
                destructive: true,
                separated: true,
                onSelect: () => setArchiving(row.original),
              },
            ]}
          />
        ),
        meta: { pin: "right", className: "w-12" },
      },
    ],
    [openMovement],
  );

  const chips: FilterChip[] = [
    ...filters.category.map((value) => ({
      id: `category-${value}`,
      label: value,
      onRemove: () =>
        setFilter(
          "category",
          filters.category.filter((item) => item !== value),
        ),
    })),
    ...filters.supplier.map((value) => ({
      id: `supplier-${value}`,
      label: value,
      onRemove: () =>
        setFilter(
          "supplier",
          filters.supplier.filter((item) => item !== value),
        ),
    })),
    ...filters.status.map((value) => ({
      id: `status-${value}`,
      label: STOCK_STATUS[value as keyof typeof STOCK_STATUS].label,
      onRemove: () =>
        setFilter(
          "status",
          filters.status.filter((item) => item !== value),
        ),
    })),
    ...filters.abc.map((value) => ({
      id: `abc-${value}`,
      label: `Classe ${value}`,
      onRemove: () =>
        setFilter(
          "abc",
          filters.abc.filter((item) => item !== value),
        ),
    })),
  ];
  const count = (key: keyof SampleProduct) => (value: string) =>
    PRODUCTS.filter((product) => String(product[key]) === value).length;

  return (
    <div className="flex flex-col gap-6">
      {withHeader ? (
        <PageHeader
          breadcrumbs={[{ label: "Stock" }, { label: "Produits" }]}
          title="Produits"
          description={`${formatQuantity(PRODUCTS.length)} produits actifs, dont ${PRODUCTS.filter((product) => product.status !== "ok").length} à surveiller.`}
          actions={
            <Button onClick={() => toast.info("Exemple : ouvre le formulaire de création.")}>
              <Plus strokeWidth={1.5} aria-hidden />
              Nouveau produit
            </Button>
          }
        />
      ) : null}
      <DataTable
        label="Produits"
        columns={columns}
        data={rows}
        getRowId={(product) => product.id}
        pagination={pagination}
        onPaginationChange={setPagination}
        isLoading={state === "loading"}
        isError={state === "error"}
        onRetry={() => toast.info("Exemple : relance la requête.")}
        emptyState={
          state === "empty" ? (
            <EmptyState
              icon={PackageSearch}
              title="Aucun produit pour le moment"
              description="Ajoutez votre premier produit pour suivre son stock."
              action={<Button>Nouveau produit</Button>}
            />
          ) : (
            <EmptyState
              icon={PackageSearch}
              title="Aucun produit ne correspond à ces filtres"
              description="Modifiez la recherche ou retirez un filtre."
              action={
                <Button
                  variant="outline"
                  onClick={() => {
                    setSearch("");
                    setFilters(NO_FILTERS);
                  }}
                >
                  Réinitialiser les filtres
                </Button>
              }
            />
          )
        }
        toolbar={(table) => (
          <DataTableToolbar
            table={table}
            search={search}
            onSearchChange={(value) => {
              setSearch(value);
              setPagination((current) => ({ ...current, pageIndex: 0 }));
            }}
            searchPlaceholder="Rechercher un produit…"
            chips={chips}
            onReset={() => {
              setSearch("");
              setFilters(NO_FILTERS);
            }}
            filters={
              <>
                <DataTableFacetedFilter
                  title="Catégorie"
                  options={options(CATEGORIES, count("category"))}
                  selected={filters.category}
                  onSelectedChange={(values) => setFilter("category", values)}
                />
                <DataTableFacetedFilter
                  title="Fournisseur"
                  options={options(
                    SUPPLIERS.map((supplier) => supplier.name),
                    count("supplier"),
                  )}
                  selected={filters.supplier}
                  onSelectedChange={(values) => setFilter("supplier", values)}
                />
                <DataTableFacetedFilter
                  title="État du stock"
                  options={(["ok", "low", "out"] as const).map((value) => ({
                    value,
                    label: STOCK_STATUS[value].label,
                    count: count("status")(value),
                  }))}
                  selected={filters.status}
                  onSelectedChange={(values) => setFilter("status", values)}
                />
                <DataTableFacetedFilter
                  title="Classe ABC"
                  options={["A", "B", "C"].map((value) => ({
                    value,
                    label: `Classe ${value}`,
                    count: PRODUCTS.filter((product) => product.abcXyz.startsWith(value)).length,
                  }))}
                  selected={filters.abc}
                  onSelectedChange={(values) => setFilter("abc", values)}
                />
              </>
            }
            actions={
              <Button
                variant="outline"
                onClick={() => toast.success("Export Excel prêt : produits-22-12-2026.xlsx")}
              >
                <Download strokeWidth={1.5} aria-hidden />
                <ToolbarLabel>Exporter</ToolbarLabel>
              </Button>
            }
          />
        )}
      />
      <p className="text-xs text-muted-foreground">
        La{" "}
        <Term explanation="Nombre de jours que le stock actuel peut couvrir au rythme de la demande prévue.">
          couverture
        </Term>{" "}
        est calculée par la dernière analyse.
      </p>
      <AlertDialog open={archiving !== null} onOpenChange={(open) => !open && setArchiving(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Archiver ce produit ?</AlertDialogTitle>
            <AlertDialogDescription>
              {archiving?.name} n&apos;apparaîtra plus dans les listes ni dans les analyses. Son
              historique de mouvements est conservé.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Annuler</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={() => toast.success(`${archiving?.name ?? "Produit"} archivé`)}
            >
              Archiver
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
