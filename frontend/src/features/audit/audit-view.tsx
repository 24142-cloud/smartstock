"use client";

import type { ColumnDef } from "@tanstack/react-table";
import { ScrollText } from "lucide-react";
import { useMemo } from "react";

import { DataTableColumnHeader } from "@/components/data-table/column-header";
import { DataTable } from "@/components/data-table/data-table";
import { DataTableFacetedFilter } from "@/components/data-table/faceted-filter";
import { PeriodFilter, periodLabel } from "@/components/data-table/period-filter";
import { DataTableToolbar, type FilterChip } from "@/components/data-table/toolbar";
import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/states/empty-state";
import { Button } from "@/components/ui/button";
import { useUsers } from "@/features/users/api";
import { idsFrom, useTableUrlState } from "@/hooks/use-table-url-state";
import { countLabel, EMPTY, formatDateTime } from "@/lib/format";

import { AUDIT_ACTIONS, AUDIT_TARGETS, useAuditLog, type AuditEntry } from "./api";
import { AuditEntrySheet } from "./audit-entry-sheet";

/** Table columns → the API's `ordering` fields. */
const AUDIT_SORTABLE: Record<string, string> = { created_at: "created_at" };
const ACTION_OPTIONS = Object.entries(AUDIT_ACTIONS).map(([value, label]) => ({ value, label }));
const TARGET_OPTIONS = Object.entries(AUDIT_TARGETS).map(([value, label]) => ({ value, label }));
const DAY = /^\d{4}-\d{2}-\d{2}$/;

function auditColumns(open: (entry: AuditEntry) => void): ColumnDef<AuditEntry>[] {
  return [
    {
      id: "created_at",
      accessorKey: "created_at",
      header: ({ column }) => <DataTableColumnHeader column={column} title="Date" />,
      cell: ({ row }) => (
        <span className="whitespace-nowrap tabular-nums">
          {formatDateTime(row.original.created_at)}
        </span>
      ),
      enableHiding: false,
      meta: { label: "Date", className: "w-40" },
    },
    {
      id: "actor",
      header: "Auteur",
      cell: ({ row }) =>
        row.original.actor ? (
          row.original.actor.full_name
        ) : (
          <span className="text-muted-foreground">Système</span>
        ),
      enableSorting: false,
      meta: { label: "Auteur", className: "w-44" },
    },
    {
      id: "action",
      header: "Action",
      cell: ({ row }) => <span className="font-medium">{row.original.action_display}</span>,
      enableSorting: false,
      meta: { label: "Action" },
    },
    {
      id: "target",
      header: "Objet",
      cell: ({ row }) => {
        const entry = row.original;
        return (
          <div className="min-w-0 leading-tight">
            <p className="truncate" title={entry.target_repr}>
              {entry.target_repr || EMPTY}
            </p>
            {entry.target_type_display !== entry.action_display ? (
              <p className="text-xs text-muted-foreground">{entry.target_type_display}</p>
            ) : null}
          </div>
        );
      },
      enableSorting: false,
      meta: { label: "Objet", className: "max-w-[22rem]" },
    },
    {
      id: "ip",
      header: "Adresse IP",
      cell: ({ row }) => (
        <span className="font-mono text-xs whitespace-nowrap">{row.original.ip ?? EMPTY}</span>
      ),
      enableSorting: false,
      meta: { label: "Adresse IP", priority: "low" },
    },
    {
      id: "details",
      header: () => <span className="sr-only">Détails</span>,
      cell: ({ row }) => (
        <Button
          variant="ghost"
          size="sm"
          aria-label={`Détails : ${row.original.action_display}, ${row.original.target_repr}, ${formatDateTime(row.original.created_at)}`}
          onClick={() => open(row.original)}
        >
          Détails
        </Button>
      ),
      enableSorting: false,
      enableHiding: false,
      meta: { pin: "right", className: "w-24" },
    },
  ];
}

/** « Journal »: who did what and when, with the before / after values (admin only). */
export function AuditView() {
  const state = useTableUrlState(AUDIT_SORTABLE);
  const users = useUsers({ page: 1, page_size: 100, ordering: "last_name" });

  const actorIds = state.getAll("auteur");
  const actions = state.getAll("action");
  const targets = state.getAll("objet");
  const from = state.params.get("du") ?? undefined;
  const to = state.params.get("au") ?? undefined;
  const period = {
    from: from && DAY.test(from) ? from : undefined,
    to: to && DAY.test(to) ? to : undefined,
  };
  const entryParam = Number(state.params.get("entree"));
  const openId = Number.isInteger(entryParam) && entryParam > 0 ? entryParam : null;

  const query = useAuditLog({
    search: state.query,
    actor: idsFrom(actorIds),
    action: actions.length > 0 ? actions : undefined,
    target_type: targets.length > 0 ? targets : undefined,
    date_from: period.from,
    date_to: period.to,
    ordering: state.ordering,
    page: state.page,
    page_size: state.pageSize,
  });

  const actorOptions = (users.data?.results ?? []).map((user) => ({
    value: String(user.id),
    label: user.full_name,
  }));
  const chipsOf = (key: string, values: string[], options: { value: string; label: string }[]) =>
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
    ...chipsOf("auteur", actorIds, actorOptions),
    ...chipsOf("action", actions, ACTION_OPTIONS),
    ...chipsOf("objet", targets, TARGET_OPTIONS),
  ];

  const { update } = state;
  const columns = useMemo(
    () => auditColumns((entry) => update({ entree: String(entry.id) }, { resetPage: false })),
    [update],
  );
  const count = query.data?.count;
  const hasFilters = Boolean(state.query) || chips.length > 0;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Journal"
        description={
          count === undefined
            ? "Toutes les actions enregistrées : connexions, modifications, mouvements, réceptions."
            : `${countLabel(count, "action")}${hasFilters && count > 0 ? " correspondant aux filtres" : " enregistrées, de la plus récente à la plus ancienne"}.`
        }
      />
      <DataTable
        label="Journal d'audit"
        columns={columns}
        data={query.data?.results ?? []}
        getRowId={(entry) => String(entry.id)}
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
              icon={ScrollText}
              title="Aucune action pour ces critères"
              description="Élargissez la période, modifiez la recherche ou retirez des filtres."
              action={
                <Button variant="outline" onClick={state.reset}>
                  Réinitialiser les filtres
                </Button>
              }
            />
          ) : (
            <EmptyState
              icon={ScrollText}
              title="Aucune action enregistrée"
              description="Les connexions, modifications et mouvements apparaîtront ici dès qu'ils auront lieu."
            />
          )
        }
        toolbar={(table) => (
          <DataTableToolbar
            table={table}
            search={state.search}
            onSearchChange={state.setSearch}
            searchPlaceholder="Objet : produit, commande, utilisateur…"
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
                  title="Auteur"
                  options={actorOptions}
                  selected={actorIds}
                  onSelectedChange={(values) => state.setAll("auteur", values)}
                />
                <DataTableFacetedFilter
                  title="Action"
                  options={ACTION_OPTIONS}
                  selected={actions}
                  onSelectedChange={(values) => state.setAll("action", values)}
                />
                <DataTableFacetedFilter
                  title="Type d'objet"
                  options={TARGET_OPTIONS}
                  selected={targets}
                  onSelectedChange={(values) => state.setAll("objet", values)}
                />
              </>
            }
          />
        )}
      />
      <AuditEntrySheet id={openId} onClose={() => update({ entree: null }, { resetPage: false })} />
    </div>
  );
}
