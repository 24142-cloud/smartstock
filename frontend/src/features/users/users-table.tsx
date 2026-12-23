"use client";

import type { ColumnDef, PaginationState, SortingState } from "@tanstack/react-table";
import { UserPlus, Users } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { DataTableColumnHeader } from "@/components/data-table/column-header";
import { DataTable } from "@/components/data-table/data-table";
import { DataTableFacetedFilter } from "@/components/data-table/faceted-filter";
import { DataTableRowActions, type RowAction } from "@/components/data-table/row-actions";
import { DataTableToolbar, type FilterChip } from "@/components/data-table/toolbar";
import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/states/empty-state";
import { ForbiddenPage } from "@/components/states/error-page";
import { AccountStatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { useListParams } from "@/hooks/use-list-params";
import { ApiError } from "@/lib/api/client";
import { useSession } from "@/lib/auth/session";
import { formatDate, formatDateTime, formatQuantity, formatRelative } from "@/lib/format";

import { useUsers, type User, type UserListFilters, type UserRole } from "./api";
import { ROLE_OPTIONS } from "./schemas";
import { SetPasswordDialog, StatusDialog } from "./user-dialogs";

const STATUS_OPTIONS = [
  { value: "active", label: "Actifs" },
  { value: "inactive", label: "Désactivés" },
];
const ROLE_FILTER = ROLE_OPTIONS.map(({ value, label }) => ({ value, label }));
/** Table columns that the API can sort (`ordering`). */
const SORTABLE: Record<string, string> = {
  name: "last_name",
  last_login: "last_login",
  date_joined: "date_joined",
};

/** URL params ↔ the API filters of `users/`. One value of a two-value filter = a filter. */
function filtersFrom(params: URLSearchParams): UserListFilters {
  const roles = params.getAll("role");
  const statuses = params.getAll("statut");
  return {
    search: params.get("q") || undefined,
    role: roles.length === 1 ? (roles[0] as UserRole) : undefined,
    is_active: statuses.length === 1 ? statuses[0] === "active" : undefined,
    ordering: params.get("tri") || undefined,
    page: Number(params.get("page") ?? 1) || 1,
    page_size: Number(params.get("taille") ?? 25) || 25,
  };
}

/** « Utilisateurs »: header with the count, the table, its filters and row actions. */
export function UsersView() {
  const router = useRouter();
  const me = useSession();
  const { params, update } = useListParams();
  const filters = filtersFrom(params);
  const query = useUsers(filters);
  const [statusTarget, setStatusTarget] = useState<User | null>(null);
  const [passwordTarget, setPasswordTarget] = useState<User | null>(null);

  // The search box updates the URL 300 ms after the last key stroke.
  const [search, setSearch] = useState(filters.search ?? "");
  useEffect(() => {
    if (search === (filters.search ?? "")) return;
    const timer = setTimeout(() => update({ q: search.trim() || null }), 300);
    return () => clearTimeout(timer);
  }, [search, filters.search, update]);

  const setMulti = (key: string, values: string[]) => {
    const next = new URLSearchParams(params.toString());
    next.delete(key);
    next.delete("page");
    // Every ticked value stays in the URL; the API filter applies when exactly one is.
    for (const value of values) next.append(key, value);
    router.replace(`?${next.toString()}`, { scroll: false });
  };
  const roles = params.getAll("role");
  const statuses = params.getAll("statut");

  const chips: FilterChip[] = [
    ...roles.map((value) => ({
      id: `role-${value}`,
      label: ROLE_FILTER.find((option) => option.value === value)?.label ?? value,
      onRemove: () =>
        setMulti(
          "role",
          roles.filter((role) => role !== value),
        ),
    })),
    ...statuses.map((value) => ({
      id: `statut-${value}`,
      label: STATUS_OPTIONS.find((option) => option.value === value)?.label ?? value,
      onRemove: () =>
        setMulti(
          "statut",
          statuses.filter((status) => status !== value),
        ),
    })),
  ];

  const sorting: SortingState = useMemo(() => {
    const ordering = filters.ordering;
    if (!ordering) return [];
    const field = ordering.replace(/^-/, "");
    const id = Object.entries(SORTABLE).find(([, api]) => api === field)?.[0];
    return id ? [{ id, desc: ordering.startsWith("-") }] : [];
  }, [filters.ordering]);

  const pagination: PaginationState = {
    pageIndex: filters.page - 1,
    pageSize: filters.page_size,
  };

  const columns = useMemo<ColumnDef<User>[]>(
    () => [
      {
        id: "name",
        accessorKey: "last_name",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Utilisateur" />,
        meta: { label: "Utilisateur", className: "w-[34%] max-w-0" },
        enableHiding: false,
        cell: ({ row }) => (
          <div className="min-w-0">
            <p className="truncate font-medium">
              {row.original.full_name}
              {row.original.id === me.id ? (
                <span className="ml-1.5 font-normal text-muted-foreground">(vous)</span>
              ) : null}
            </p>
            <p className="truncate text-xs text-muted-foreground">{row.original.email}</p>
          </div>
        ),
      },
      {
        id: "role",
        accessorKey: "role_display",
        header: "Rôle",
        meta: { label: "Rôle" },
        enableSorting: false,
      },
      {
        id: "status",
        accessorKey: "is_active",
        header: "État",
        meta: { label: "État" },
        enableSorting: false,
        cell: ({ row }) => <AccountStatusBadge active={row.original.is_active} />,
      },
      {
        id: "phone",
        accessorKey: "phone",
        header: "Téléphone",
        meta: { label: "Téléphone", priority: "low", className: "tabular-nums" },
        enableSorting: false,
        cell: ({ row }) => row.original.phone || <span className="text-muted-foreground">—</span>,
      },
      {
        id: "last_login",
        accessorKey: "last_login",
        header: ({ column }) => (
          <DataTableColumnHeader column={column} title="Dernière connexion" />
        ),
        meta: { label: "Dernière connexion" },
        cell: ({ row }) =>
          row.original.last_login ? (
            <time
              dateTime={row.original.last_login}
              title={formatDateTime(row.original.last_login)}
              className="tabular-nums"
            >
              {formatRelative(row.original.last_login)}
            </time>
          ) : (
            <span className="text-muted-foreground">Jamais connecté</span>
          ),
      },
      {
        id: "date_joined",
        accessorKey: "date_joined",
        header: ({ column }) => <DataTableColumnHeader column={column} title="Créé le" />,
        meta: { label: "Créé le", priority: "low", className: "tabular-nums" },
        cell: ({ row }) => formatDate(row.original.date_joined),
      },
      {
        id: "actions",
        header: () => <span className="sr-only">Actions</span>,
        meta: { pin: "right", className: "w-12" },
        enableHiding: false,
        enableSorting: false,
        cell: ({ row }) => {
          const user = row.original;
          const actions: RowAction[] = [
            { label: "Modifier", onSelect: () => router.push(`/utilisateurs/${user.id}/modifier`) },
            { label: "Définir le mot de passe", onSelect: () => setPasswordTarget(user) },
          ];
          if (user.id !== me.id) {
            actions.push(
              user.is_active
                ? {
                    label: "Désactiver le compte",
                    destructive: true,
                    separated: true,
                    onSelect: () => setStatusTarget(user),
                  }
                : {
                    label: "Réactiver le compte",
                    separated: true,
                    onSelect: () => setStatusTarget(user),
                  },
            );
          }
          return <DataTableRowActions label={user.full_name} actions={actions} />;
        },
      },
    ],
    [me.id, router],
  );

  const hasFilters = Boolean(filters.search) || chips.length > 0;

  const count = query.data?.count;
  // The API refuses the role (changed during the session): the designed 403 page.
  if (query.error instanceof ApiError && query.error.status === 403) return <ForbiddenPage />;
  return (
    <>
      <PageHeader
        title="Utilisateurs"
        description={
          count === undefined
            ? "Les comptes des personnes qui utilisent SmartStock et leur rôle."
            : `${formatQuantity(count)} ${count > 1 ? "comptes" : "compte"} · le rôle décide des pages et des actions autorisées.`
        }
        actions={
          <Button asChild>
            <Link href="/utilisateurs/nouveau">
              <UserPlus strokeWidth={1.5} aria-hidden />
              Nouvel utilisateur
            </Link>
          </Button>
        }
      />
      <DataTable
        label="Utilisateurs"
        columns={columns}
        data={query.data?.results ?? []}
        getRowId={(user) => String(user.id)}
        rowCount={query.data?.count ?? 0}
        pagination={pagination}
        onPaginationChange={(updater) => {
          const next = typeof updater === "function" ? updater(pagination) : updater;
          update(
            {
              page: next.pageIndex > 0 ? String(next.pageIndex + 1) : null,
              taille: next.pageSize !== 25 ? String(next.pageSize) : null,
            },
            { resetPage: false },
          );
        }}
        sorting={sorting}
        onSortingChange={(updater) => {
          const next = typeof updater === "function" ? updater(sorting) : updater;
          const first = next[0];
          update({ tri: first ? `${first.desc ? "-" : ""}${SORTABLE[first.id]}` : null });
        }}
        isLoading={query.isPending}
        isError={query.isError}
        onRetry={() => void query.refetch()}
        emptyState={
          hasFilters ? (
            <EmptyState
              icon={Users}
              title="Aucun utilisateur ne correspond à ces critères"
              description="Modifiez la recherche ou retirez des filtres."
              action={
                <Button variant="outline" onClick={() => router.replace("?", { scroll: false })}>
                  Réinitialiser les filtres
                </Button>
              }
            />
          ) : (
            <EmptyState
              icon={Users}
              title="Aucun utilisateur"
              description="Créez le compte de chaque personne qui gère le stock."
              action={
                <Button variant="outline" asChild>
                  <Link href="/utilisateurs/nouveau">
                    <UserPlus strokeWidth={1.5} aria-hidden />
                    Nouvel utilisateur
                  </Link>
                </Button>
              }
            />
          )
        }
        toolbar={(table) => (
          <DataTableToolbar
            table={table}
            search={search}
            onSearchChange={setSearch}
            searchPlaceholder="Rechercher un nom ou un email…"
            filters={
              <>
                <DataTableFacetedFilter
                  title="Rôle"
                  options={ROLE_FILTER}
                  selected={roles}
                  onSelectedChange={(values) => setMulti("role", values)}
                />
                <DataTableFacetedFilter
                  title="État"
                  options={STATUS_OPTIONS}
                  selected={statuses}
                  onSelectedChange={(values) => setMulti("statut", values)}
                />
              </>
            }
            chips={chips}
            onReset={() => {
              setSearch("");
              router.replace("?", { scroll: false });
            }}
          />
        )}
      />
      <StatusDialog user={statusTarget} onClose={() => setStatusTarget(null)} />
      <SetPasswordDialog user={passwordTarget} onClose={() => setPasswordTarget(null)} />
    </>
  );
}
