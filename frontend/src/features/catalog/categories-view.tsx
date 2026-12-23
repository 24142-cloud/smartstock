"use client";

import type { ColumnDef } from "@tanstack/react-table";
import { Archive, Plus, Tags } from "lucide-react";
import { useMemo, useState } from "react";

import { DataTableColumnHeader } from "@/components/data-table/column-header";
import { DataTable } from "@/components/data-table/data-table";
import { DataTableRowActions, type RowAction } from "@/components/data-table/row-actions";
import { DataTableToolbar, type FilterChip } from "@/components/data-table/toolbar";
import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/states/empty-state";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useTableUrlState } from "@/hooks/use-table-url-state";
import { useSession } from "@/lib/auth/session";
import { countLabel, formatQuantity } from "@/lib/format";

import { useCategories, type Category } from "./api";
import { CategoryDialog, type CategoryDialogState } from "./category-dialog";
import { CategoryProductsSheet } from "./category-products-sheet";
import { DeleteCategoryDialog, useRestore } from "./catalog-dialogs";

const SORTABLE: Record<string, string> = { name: "name", products: "product_count" };

/** « Catégories »: list with the number of active products, create / edit / delete. */
export function CategoriesView() {
  const isAdmin = useSession().role === "ADMIN";
  const state = useTableUrlState(SORTABLE);
  const restore = useRestore();
  const [editing, setEditing] = useState<CategoryDialogState>(null);
  const [deleting, setDeleting] = useState<Category | null>(null);
  const [viewing, setViewing] = useState<Category | null>(null);
  const archived = state.params.get("archives") === "1";

  const query = useCategories({
    search: state.query,
    is_active: archived ? false : undefined,
    ordering: state.ordering,
    page: state.page,
    page_size: state.pageSize,
  });

  const chips: FilterChip[] = archived
    ? [
        {
          id: "archives",
          label: "Catégories archivées",
          onRemove: () => state.update({ archives: null }),
        },
      ]
    : [];

  const columns = useMemo<ColumnDef<Category>[]>(
    () => [
      {
        id: "name",
        accessorKey: "name",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Catégorie" />,
        cell: ({ row }) => (
          <button
            type="button"
            onClick={() => setViewing(row.original)}
            className="text-left font-medium hover:underline"
          >
            {row.original.name}
          </button>
        ),
        enableHiding: false,
        meta: { label: "Catégorie", className: "w-64" },
      },
      {
        id: "description",
        accessorKey: "description",
        header: "Description",
        enableSorting: false,
        cell: ({ row }) =>
          row.original.description ? (
            <Tooltip>
              <TooltipTrigger asChild>
                <span className="block max-w-md truncate text-muted-foreground">
                  {row.original.description}
                </span>
              </TooltipTrigger>
              <TooltipContent className="max-w-sm">{row.original.description}</TooltipContent>
            </Tooltip>
          ) : (
            <span className="text-muted-foreground">—</span>
          ),
        meta: { label: "Description" },
      },
      {
        id: "products",
        accessorKey: "product_count",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Produits actifs" />,
        cell: ({ row }) => formatQuantity(row.original.product_count),
        meta: { label: "Produits actifs", align: "right", className: "w-36" },
      },
      {
        id: "actions",
        enableHiding: false,
        enableSorting: false,
        header: () => <span className="sr-only">Actions</span>,
        cell: ({ row }) => {
          const category = row.original;
          const actions: RowAction[] = [
            { label: "Voir les produits", onSelect: () => setViewing(category) },
          ];
          if (isAdmin) {
            actions.push({
              label: "Modifier",
              onSelect: () => setEditing({ mode: "edit", category }),
            });
            actions.push(
              category.is_active
                ? {
                    label: "Supprimer",
                    destructive: true,
                    separated: true,
                    onSelect: () => setDeleting(category),
                  }
                : {
                    label: "Restaurer",
                    separated: true,
                    onSelect: () => void restore("category", category),
                  },
            );
          }
          return <DataTableRowActions label={category.name} actions={actions} />;
        },
        meta: { pin: "right", className: "w-12" },
      },
    ],
    [isAdmin, restore],
  );

  const count = query.data?.count;
  const hasFilters = Boolean(state.query) || archived;
  const newCategory = isAdmin ? (
    <Button onClick={() => setEditing({ mode: "create" })}>
      <Plus strokeWidth={1.5} aria-hidden />
      Nouvelle catégorie
    </Button>
  ) : null;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Catégories"
        description={
          count === undefined
            ? "Le classement des produits du catalogue."
            : `${countLabel(count, "catégorie", archived ? "archivée" : "", true)}.`
        }
        actions={newCategory}
      />
      <DataTable
        label="Catégories"
        columns={columns}
        data={query.data?.results ?? []}
        getRowId={(category) => String(category.id)}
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
              icon={Tags}
              title={
                archived && !state.query
                  ? "Aucune catégorie archivée"
                  : "Aucune catégorie ne correspond à cette recherche"
              }
              action={
                <Button variant="outline" onClick={state.reset}>
                  Réinitialiser les filtres
                </Button>
              }
            />
          ) : (
            <EmptyState
              icon={Tags}
              title="Aucune catégorie pour l'instant"
              description={
                isAdmin
                  ? "Créez les catégories qui rangeront vos produits (Alimentation, Boissons…)."
                  : "Un administrateur crée les catégories du catalogue ; elles apparaîtront ici."
              }
              action={
                isAdmin ? (
                  <Button variant="outline" onClick={() => setEditing({ mode: "create" })}>
                    <Plus strokeWidth={1.5} aria-hidden />
                    Nouvelle catégorie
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
            searchPlaceholder="Rechercher une catégorie…"
            chips={chips}
            onReset={state.reset}
            filters={
              <Button
                variant={archived ? "secondary" : "outline"}
                aria-pressed={archived}
                onClick={() => state.update({ archives: archived ? null : "1" })}
              >
                <Archive className="text-muted-foreground" strokeWidth={1.5} aria-hidden />
                Archivées
              </Button>
            }
          />
        )}
      />
      <CategoryDialog state={editing} onClose={() => setEditing(null)} />
      <DeleteCategoryDialog category={deleting} onClose={() => setDeleting(null)} />
      <CategoryProductsSheet category={viewing} onClose={() => setViewing(null)} />
    </div>
  );
}
