"use client";

import type { ColumnDef } from "@tanstack/react-table";
import { Archive, Plus, Truck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import { DataTableColumnHeader } from "@/components/data-table/column-header";
import { DataTable } from "@/components/data-table/data-table";
import { DataTableRowActions, type RowAction } from "@/components/data-table/row-actions";
import { DataTableToolbar, type FilterChip } from "@/components/data-table/toolbar";
import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/states/empty-state";
import { ValuePill } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { useTableUrlState } from "@/hooks/use-table-url-state";
import { useSession } from "@/lib/auth/session";
import { countLabel, formatPhone, formatQuantity } from "@/lib/format";

import { useSuppliers, type Supplier } from "./api";
import { DeleteSupplierDialog, useRestore } from "./catalog-dialogs";

const SORTABLE: Record<string, string> = {
  name: "name",
  lead_time: "lead_time_days",
  products: "product_count",
};

/** « Fournisseurs »: list with contact, announced lead time and active products. */
export function SuppliersView() {
  const router = useRouter();
  const isAdmin = useSession().role === "ADMIN";
  const state = useTableUrlState(SORTABLE);
  const restore = useRestore();
  const [deleting, setDeleting] = useState<Supplier | null>(null);
  const archived = state.params.get("archives") === "1";

  const query = useSuppliers({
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
          label: "Fournisseurs archivés",
          onRemove: () => state.update({ archives: null }),
        },
      ]
    : [];

  const columns = useMemo<ColumnDef<Supplier>[]>(
    () => [
      {
        id: "name",
        accessorKey: "name",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Fournisseur" />,
        cell: ({ row }) => (
          <div className="max-w-72 min-w-0">
            <Link
              href={`/fournisseurs/${row.original.id}`}
              className="block truncate font-medium hover:underline"
            >
              {row.original.name}
            </Link>
            <p className="truncate text-xs text-muted-foreground">
              {row.original.contact_person || "Contact non renseigné"}
            </p>
          </div>
        ),
        enableHiding: false,
        meta: { label: "Fournisseur" },
      },
      {
        id: "phone",
        accessorKey: "phone",
        header: "Téléphone",
        enableSorting: false,
        cell: ({ row }) => (
          <span className="whitespace-nowrap tabular-nums">{formatPhone(row.original.phone)}</span>
        ),
        meta: { label: "Téléphone" },
      },
      {
        id: "email",
        accessorKey: "email",
        header: "Email",
        enableSorting: false,
        cell: ({ row }) => (
          <span className="block max-w-56 truncate text-muted-foreground">
            {row.original.email || "—"}
          </span>
        ),
        meta: { label: "Adresse email", priority: "low" },
      },
      {
        id: "lead_time",
        accessorKey: "lead_time_days",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Délai annoncé" />,
        cell: ({ row }) => <ValuePill>{formatQuantity(row.original.lead_time_days)} j</ValuePill>,
        meta: { label: "Délai annoncé", align: "right" },
      },
      {
        id: "products",
        accessorKey: "product_count",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Produits actifs" />,
        cell: ({ row }) => formatQuantity(row.original.product_count),
        meta: { label: "Produits actifs", align: "right" },
      },
      {
        id: "actions",
        enableHiding: false,
        enableSorting: false,
        header: () => <span className="sr-only">Actions</span>,
        cell: ({ row }) => {
          const supplier = row.original;
          const actions: RowAction[] = [
            { label: "Voir la fiche", onSelect: () => router.push(`/fournisseurs/${supplier.id}`) },
          ];
          if (isAdmin) {
            actions.push({
              label: "Modifier",
              onSelect: () => router.push(`/fournisseurs/${supplier.id}/modifier`),
            });
            actions.push(
              supplier.is_active
                ? {
                    label: "Supprimer",
                    destructive: true,
                    separated: true,
                    onSelect: () => setDeleting(supplier),
                  }
                : {
                    label: "Restaurer",
                    separated: true,
                    onSelect: () => void restore("supplier", supplier),
                  },
            );
          }
          return <DataTableRowActions label={supplier.name} actions={actions} />;
        },
        meta: { pin: "right", className: "w-12" },
      },
    ],
    [isAdmin, restore, router],
  );

  const count = query.data?.count;
  const hasFilters = Boolean(state.query) || archived;
  const newSupplier = isAdmin ? (
    <Button asChild>
      <Link href="/fournisseurs/nouveau">
        <Plus strokeWidth={1.5} aria-hidden />
        Nouveau fournisseur
      </Link>
    </Button>
  ) : null;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Fournisseurs"
        description={
          count === undefined
            ? "Les fournisseurs qui livrent les produits du catalogue."
            : `${countLabel(count, "fournisseur", archived ? "archivé" : "")}.`
        }
        actions={newSupplier}
      />
      <DataTable
        label="Fournisseurs"
        columns={columns}
        data={query.data?.results ?? []}
        getRowId={(supplier) => String(supplier.id)}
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
              icon={Truck}
              title={
                archived && !state.query
                  ? "Aucun fournisseur archivé"
                  : "Aucun fournisseur ne correspond à cette recherche"
              }
              action={
                <Button variant="outline" onClick={state.reset}>
                  Réinitialiser les filtres
                </Button>
              }
            />
          ) : (
            <EmptyState
              icon={Truck}
              title="Aucun fournisseur pour l'instant"
              description={
                isAdmin
                  ? "Ajoutez les fournisseurs qui vous livrent : chaque produit en a un."
                  : "Un administrateur ajoute les fournisseurs ; ils apparaîtront ici."
              }
              action={
                isAdmin ? (
                  <Button variant="outline" asChild>
                    <Link href="/fournisseurs/nouveau">
                      <Plus strokeWidth={1.5} aria-hidden />
                      Nouveau fournisseur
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
            searchPlaceholder="Rechercher un nom, un contact, un téléphone…"
            chips={chips}
            onReset={state.reset}
            filters={
              <Button
                variant={archived ? "secondary" : "outline"}
                aria-pressed={archived}
                onClick={() => state.update({ archives: archived ? null : "1" })}
              >
                <Archive className="text-muted-foreground" strokeWidth={1.5} aria-hidden />
                Archivés
              </Button>
            }
          />
        )}
      />
      <DeleteSupplierDialog supplier={deleting} onClose={() => setDeleting(null)} />
    </div>
  );
}
