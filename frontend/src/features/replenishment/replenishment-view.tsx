"use client";

import type { ColumnDef, OnChangeFn, RowSelectionState } from "@tanstack/react-table";
import { ShoppingCart } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";

import { DataTableColumnHeader } from "@/components/data-table/column-header";
import { DataTable } from "@/components/data-table/data-table";
import { DataTableFacetedFilter } from "@/components/data-table/faceted-filter";
import { DataTableRowActions, type RowAction } from "@/components/data-table/row-actions";
import { DataTableToolbar, type FilterChip } from "@/components/data-table/toolbar";
import { KpiTile } from "@/components/kpi-tile";
import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/states/empty-state";
import { ErrorState } from "@/components/states/error-state";
import { PRIORITY, StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { ABC_OPTIONS } from "@/features/analytics/classes";
import { useSupplierOptions } from "@/features/catalog/api";
import { idsFrom, useTableUrlState } from "@/hooks/use-table-url-state";
import { useSession } from "@/lib/auth/session";
import {
  countLabel,
  formatCompactCurrency,
  formatCurrency,
  formatDateTime,
  formatPercent,
  formatQuantity,
  zonedParts,
} from "@/lib/format";

import {
  useRecommendations,
  useRecommendationSummary,
  type Recommendation,
  type RecommendationSummary,
} from "./api";
import { CreateOrdersDialog } from "./create-orders-dialog";
import { DismissDialog } from "./dismiss-dialog";
import { CoverBar, dueLabel, PRIORITY_OPTIONS, ReplenishmentTerm } from "./labels";
import { RecommendationSheet } from "./recommendation-sheet";

/** Table columns → the API's `ordering` fields. */
const SORTABLE: Record<string, string> = {
  priority: "priority",
  cover: "days_of_cover",
  date: "suggested_date",
  cost: "estimated_cost",
};

const STATUS_OPTIONS = [
  { value: "OPEN", label: "À traiter" },
  { value: "ORDERED", label: "Commandées" },
  { value: "DISMISSED", label: "Ignorées" },
];

const DUE_OPTIONS = [{ value: "maintenant", label: "À commander maintenant" }];

type Handlers = {
  today: string;
  open: (rec: Recommendation) => void;
  order: (rec: Recommendation) => void;
  dismiss: (rec: Recommendation) => void;
};

function recommendationColumns({ today, open, order, dismiss }: Handlers) {
  const columns: ColumnDef<Recommendation>[] = [
    {
      id: "select",
      header: ({ table }) => (
        <Checkbox
          checked={
            table.getIsAllPageRowsSelected()
              ? true
              : table.getIsSomePageRowsSelected()
                ? "indeterminate"
                : false
          }
          onCheckedChange={(value) => table.toggleAllPageRowsSelected(value === true)}
          disabled={!table.getRowModel().rows.some((row) => row.getCanSelect())}
          aria-label="Sélectionner les recommandations de la page"
        />
      ),
      cell: ({ row }) => (
        <Checkbox
          checked={row.getIsSelected()}
          onCheckedChange={(value) => row.toggleSelected(value === true)}
          disabled={!row.getCanSelect()}
          aria-label={`Sélectionner ${row.original.product.name}`}
        />
      ),
      enableSorting: false,
      enableHiding: false,
      meta: { label: "Sélection", className: "w-10" },
    },
    {
      id: "priority",
      header: ({ column }) => <DataTableColumnHeader column={column} title="Priorité" />,
      cell: ({ row }) => (
        <div className="flex flex-col items-start gap-1">
          {/* The column says « Priorité »: the badge keeps only the level. */}
          <StatusBadge tone={PRIORITY[row.original.priority].tone}>
            {row.original.priority_display}
          </StatusBadge>
          {row.original.status !== "OPEN" ? (
            <StatusBadge tone={row.original.status === "ORDERED" ? "success" : "neutral"}>
              {row.original.status_display}
            </StatusBadge>
          ) : null}
        </div>
      ),
      enableHiding: false,
      meta: { label: "Priorité", className: "w-24" },
    },
    {
      id: "product",
      header: "Produit",
      enableSorting: false,
      cell: ({ row }) => (
        <div className="max-w-48 min-w-0">
          <button
            type="button"
            onClick={() => open(row.original)}
            className="block max-w-full truncate rounded-sm text-left font-medium outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
            title={row.original.product.name}
          >
            {row.original.product.name}
          </button>
          <p className="truncate text-xs text-muted-foreground">
            <span className="font-mono">{row.original.product.reference}</span> ·{" "}
            {row.original.product.category}
          </p>
        </div>
      ),
      enableHiding: false,
      meta: { label: "Produit" },
    },
    {
      id: "supplier",
      header: "Fournisseur",
      enableSorting: false,
      cell: ({ row }) => (
        <p className="max-w-40 truncate" title={row.original.product.supplier.name}>
          {row.original.product.supplier.name}
        </p>
      ),
      meta: { label: "Fournisseur", priority: "low" },
    },
    {
      id: "stock",
      header: () => <ReplenishmentTerm term="position">Stock / position</ReplenishmentTerm>,
      enableSorting: false,
      cell: ({ row }) => (
        <div className="text-right">
          <p className="tabular-nums">{formatQuantity(row.original.on_hand)}</p>
          <p className="text-xs text-muted-foreground tabular-nums">
            position {formatQuantity(row.original.inventory_position)}
          </p>
        </div>
      ),
      meta: { label: "Stock / position", align: "right" },
    },
    {
      id: "cover",
      header: ({ column }) => (
        <DataTableColumnHeader
          column={column}
          title={<ReplenishmentTerm term="cover">Couverture</ReplenishmentTerm>}
        />
      ),
      cell: ({ row }) => (
        <CoverBar
          className="w-28"
          cover={row.original.days_of_cover}
          leadTime={row.original.lead_time_mean_days}
          priority={row.original.priority}
        />
      ),
      meta: { label: "Couverture", className: "w-32" },
    },
    {
      id: "quantity",
      header: "Quantité",
      enableSorting: false,
      cell: ({ row }) => (
        <div className="text-right">
          <p className="font-medium tabular-nums">{formatQuantity(row.original.suggested_qty)}</p>
          <p className="text-xs text-muted-foreground tabular-nums">
            point {formatQuantity(row.original.reorder_point)}
          </p>
        </div>
      ),
      meta: { label: "Quantité suggérée", align: "right" },
    },
    {
      id: "date",
      header: ({ column }) => <DataTableColumnHeader column={column} title="Commander" />,
      cell: ({ row }) => {
        const due = row.original.suggested_date <= today;
        return (
          <div>
            <p className={due ? "font-medium" : "tabular-nums"}>
              {dueLabel(row.original.suggested_date, today)}
            </p>
            {row.original.within_budget === false ? (
              <p className="text-xs text-warning" title={row.original.budget_note}>
                Hors budget
              </p>
            ) : null}
          </div>
        );
      },
      meta: { label: "Date suggérée", className: "w-28" },
    },
    {
      id: "cost",
      header: ({ column }) => <DataTableColumnHeader column={column} title="Coût estimé" />,
      cell: ({ row }) => (
        <p className="text-right font-medium tabular-nums">
          {formatCurrency(row.original.estimated_cost)}
        </p>
      ),
      meta: { label: "Coût estimé", align: "right" },
    },
    {
      id: "actions",
      header: () => <span className="sr-only">Actions</span>,
      enableSorting: false,
      enableHiding: false,
      cell: ({ row }) => {
        const rec = row.original;
        const actions: RowAction[] = [{ label: "Voir le détail", onSelect: () => open(rec) }];
        if (rec.status === "OPEN") {
          actions.push({ label: "Créer la commande", onSelect: () => order(rec) });
          actions.push({ label: "Ignorer", separated: true, onSelect: () => dismiss(rec) });
        }
        return <DataTableRowActions label={rec.product.name} actions={actions} />;
      },
      meta: { label: "Actions", pin: "right", className: "w-12" },
    },
  ];
  return columns;
}

function SummarySkeleton() {
  return (
    <div className="flex flex-col gap-6" aria-hidden>
      <div className="grid gap-6 md:grid-cols-3">
        <Skeleton className="h-[8.5rem] rounded-xl" />
        <Skeleton className="h-[8.5rem] rounded-xl" />
        <Skeleton className="h-[8.5rem] rounded-xl" />
      </div>
      <Skeleton className="h-[4.5rem] rounded-xl" />
      <Skeleton className="h-96 rounded-xl" />
    </div>
  );
}

/** Priority counts (quick filters) and, with a purchase budget, how much of it is used. */
function SummaryBar({
  summary,
  priorities,
  onPriority,
}: {
  summary: RecommendationSummary;
  priorities: string[];
  onPriority: (values: string[]) => void;
}) {
  const budget = summary.budget;
  const used = budget ? Number(budget.used) : 0;
  const amount = budget ? Number(budget.amount) : 0;
  return (
    <Card className="flex flex-col gap-4 px-6 py-4 lg:flex-row lg:items-center lg:gap-8">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-sm font-semibold">Recommandations à traiter</h2>
        <ul className="flex flex-wrap gap-2" aria-label="Recommandations par priorité">
          {PRIORITY_OPTIONS.map((option) => {
            const active = priorities.length === 1 && priorities[0] === option.value;
            return (
              <li key={option.value}>
                <button
                  type="button"
                  aria-pressed={active}
                  onClick={() => onPriority(active ? [] : [option.value])}
                  className="inline-flex h-7 items-center gap-1.5 rounded-full bg-muted px-3 text-xs font-medium text-foreground/80 outline-none hover:bg-muted/70 focus-visible:ring-2 focus-visible:ring-ring aria-pressed:bg-primary aria-pressed:text-primary-foreground"
                >
                  {option.label}
                  <span className="font-semibold tabular-nums">
                    {formatQuantity(summary.priorities[option.value])}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      </div>
      {budget ? (
        <div className="flex min-w-0 flex-1 flex-col gap-1.5">
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 text-sm">
            <span className="font-medium">Budget d&apos;achat</span>
            <span className="text-muted-foreground tabular-nums">
              {formatCurrency(budget.used)} engagés sur {formatCurrency(budget.amount)}
              {budget.excluded_count > 0
                ? ` · ${countLabel(budget.excluded_count, "commande", "", true)} hors budget`
                : ""}
            </span>
          </div>
          <Progress
            value={amount > 0 ? Math.min((used / amount) * 100, 100) : 0}
            aria-label="Part du budget d'achat utilisée"
          />
        </div>
      ) : (
        <p className="text-sm text-muted-foreground">
          Aucun budget d&apos;achat : toutes les commandes à passer sont retenues.
        </p>
      )}
    </Card>
  );
}

/** Who can read the selection: « 3 sélectionnées · 2 fournisseurs ». */
function selectionLabel(selected: Recommendation[]): string {
  const suppliers = new Set(selected.map((rec) => rec.product.supplier.id)).size;
  const total = selected.reduce((sum, rec) => sum + Number(rec.estimated_cost), 0);
  return `${countLabel(selected.length, "recommandation", "sélectionnée", true)} · ${countLabel(suppliers, "fournisseur")} · ${formatCurrency(total)}`;
}

/**
 * « Réapprovisionnement »: what to order, how much and when, from the latest replenishment
 * run. Rows can be selected and turned into one order per supplier; a row opens its
 * rationale, values and simulation in a side sheet.
 */
export function ReplenishmentView() {
  const isAdmin = useSession().role === "ADMIN";
  const state = useTableUrlState(SORTABLE);
  const summary = useRecommendationSummary();
  const suppliers = useSupplierOptions();
  const today = zonedParts(new Date()).day;

  const priorities = state.getAll("priorite");
  const supplierIds = state.getAll("fournisseur");
  const abcClasses = state.getAll("abc");
  const statuses = state.getAll("etat");
  const due = state.getAll("echeance");

  const ready = summary.data?.run_id != null;
  const query = useRecommendations(
    {
      search: state.query,
      priority: priorities.length > 0 ? priorities : undefined,
      supplier: idsFrom(supplierIds),
      abc_class: abcClasses.length > 0 ? abcClasses : undefined,
      status: statuses.length > 0 ? statuses : undefined,
      due_before: due.includes("maintenant") ? today : undefined,
      ordering: state.ordering,
      page: state.page,
      page_size: state.pageSize,
    },
    ready,
  );

  // Selection survives paging and filtering: the selected rows are kept by id.
  const [selected, setSelected] = useState<Record<string, Recommendation>>({});
  const rowSelection = useMemo<RowSelectionState>(
    () => Object.fromEntries(Object.keys(selected).map((id) => [id, true])),
    [selected],
  );
  const onRowSelectionChange: OnChangeFn<RowSelectionState> = (updater) => {
    const next = typeof updater === "function" ? updater(rowSelection) : updater;
    const visible = new Map((query.data?.results ?? []).map((rec) => [String(rec.id), rec]));
    setSelected((current) => {
      const result: Record<string, Recommendation> = {};
      for (const [id, on] of Object.entries(next)) {
        const rec = current[id] ?? visible.get(id);
        if (on && rec && rec.status === "OPEN") result[id] = rec;
      }
      return result;
    });
  };
  const selection = Object.values(selected);

  const [ordering, setOrdering] = useState<Recommendation[] | null>(null);
  const [dismissing, setDismissing] = useState<Recommendation | null>(null);
  const openParam = Number(state.params.get("recommandation"));
  const openId = Number.isInteger(openParam) && openParam > 0 ? openParam : null;

  const handlers = useMemo<Handlers>(
    () => ({
      today,
      open: (rec) => state.update({ recommandation: String(rec.id) }, { resetPage: false }),
      order: (rec) => setOrdering([rec]),
      dismiss: (rec) => setDismissing(rec),
    }),
    // `state.update` is stable (URL params); the handlers only change with the day.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [today],
  );
  const columns = useMemo(() => recommendationColumns(handlers), [handlers]);

  const supplierOptions = (suppliers.data ?? []).map((supplier) => ({
    value: String(supplier.id),
    label: supplier.name,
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
  const chips: FilterChip[] = [
    ...chipsOf("priorite", priorities, PRIORITY_OPTIONS),
    ...chipsOf("fournisseur", supplierIds, supplierOptions),
    ...chipsOf("abc", abcClasses, ABC_OPTIONS),
    ...chipsOf("etat", statuses, STATUS_OPTIONS),
    ...chipsOf("echeance", due, DUE_OPTIONS),
  ];

  const data = summary.data;
  const header = (
    <PageHeader
      title="Réapprovisionnement"
      description={
        data?.run_id && data.generated_at ? (
          <>
            Quoi commander, combien et quand, d&apos;après les prévisions et les délais des
            fournisseurs ·{" "}
            <Link
              href={`/analyses?execution=${data.run_id}`}
              className="text-link underline underline-offset-2"
            >
              Calculé le {formatDateTime(data.generated_at)}
            </Link>
          </>
        ) : (
          "Quoi commander, combien et quand, d'après les prévisions et les délais des fournisseurs."
        )
      }
      actions={
        ready ? (
          <Button disabled={selection.length === 0} onClick={() => setOrdering(selection)}>
            <ShoppingCart strokeWidth={1.5} aria-hidden />
            Créer les commandes
            {selection.length > 0 ? (
              <>
                {" "}
                <span className="tabular-nums">({selection.length})</span>
              </>
            ) : null}
          </Button>
        ) : null
      }
    />
  );

  if (summary.isError) {
    return (
      <div className="flex flex-col gap-6">
        {header}
        <Card>
          <ErrorState onRetry={() => void summary.refetch()} />
        </Card>
      </div>
    );
  }
  if (!data) {
    return (
      <div className="flex flex-col gap-6">
        {header}
        <SummarySkeleton />
      </div>
    );
  }
  if (data.run_id === null) {
    return (
      <div className="flex flex-col gap-6">
        {header}
        <Card>
          <EmptyState
            icon={ShoppingCart}
            title="Le réapprovisionnement n'a pas encore été calculé"
            description={
              isAdmin
                ? "Lancez-le depuis Analyses (après les prévisions) ; il est aussi recalculé chaque nuit à 02:00 si l'analyse nocturne est activée."
                : "Il est calculé chaque nuit, ou lancé par un administrateur depuis Analyses."
            }
            action={
              <Button variant="outline" asChild>
                <Link href="/analyses">Voir les analyses</Link>
              </Button>
            }
          />
        </Card>
      </div>
    );
  }

  const simulation = data.simulation;
  const count = query.data?.count;
  const hasFilters = Boolean(state.query) || chips.length > 0;

  return (
    <div className="flex flex-col gap-6">
      {header}
      <div className="grid gap-6 md:grid-cols-3">
        <KpiTile
          label="Commandes à passer"
          value={formatQuantity(data.to_order_count)}
          tone={data.high_priority_count > 0 ? "danger" : "default"}
          hint={
            data.to_order_count > 0
              ? `Point de commande atteint aujourd'hui · ${countLabel(data.open_count, "recommandation", "", true)} à traiter en tout.`
              : `Aucun produit n'atteint son point de commande · ${countLabel(data.open_count, "recommandation", "", true)} pour plus tard.`
          }
        />
        <KpiTile
          label="Coût estimé"
          value={formatCompactCurrency(data.total_estimated_cost)}
          hint={
            data.to_order_count > 0
              ? `${formatCurrency(data.total_estimated_cost)} pour les commandes à passer maintenant.`
              : "Rien à commander aujourd'hui."
          }
        />
        <KpiTile
          label={simulation ? `Jours de rupture simulés (${simulation.months} mois)` : "Simulation"}
          value={simulation ? formatQuantity(simulation.recommended.stockout_days) : "—"}
          hint={
            simulation
              ? `Contre ${formatQuantity(simulation.current.stockout_days)} avec les seuils actuels · taux de service ${formatPercent(simulation.recommended.fill_rate)} contre ${formatPercent(simulation.current.fill_rate)}.`
              : "Aucun produit n'avait assez d'historique pour être simulé."
          }
        />
      </div>
      <SummaryBar
        summary={data}
        priorities={priorities}
        onPriority={(values) => state.setAll("priorite", values)}
      />
      <section aria-label="Recommandations" className="flex flex-col gap-3">
        {selection.length > 0 ? (
          <div className="flex flex-wrap items-center gap-3 rounded-full bg-card px-5 py-2 text-sm shadow-card">
            <span className="font-medium tabular-nums" aria-live="polite">
              {selectionLabel(selection)}
            </span>
            <Button variant="ghost" size="sm" onClick={() => setSelected({})}>
              Désélectionner
            </Button>
          </div>
        ) : null}
        <DataTable
          label="Recommandations de réapprovisionnement"
          columns={columns}
          data={query.data?.results ?? []}
          getRowId={(row) => String(row.id)}
          rowCount={count ?? 0}
          pagination={state.pagination}
          onPaginationChange={state.onPaginationChange}
          sorting={state.sorting}
          onSortingChange={state.onSortingChange}
          rowSelection={rowSelection}
          onRowSelectionChange={onRowSelectionChange}
          canSelectRow={(rec) => rec.status === "OPEN"}
          onRowClick={handlers.open}
          isLoading={query.isPending}
          isError={query.isError}
          onRetry={() => void query.refetch()}
          emptyState={
            hasFilters ? (
              <EmptyState
                icon={ShoppingCart}
                title="Aucune recommandation pour ces critères"
                description="Modifiez la recherche ou retirez des filtres."
                action={
                  <Button variant="outline" onClick={state.reset}>
                    Réinitialiser les filtres
                  </Button>
                }
              />
            ) : (
              <EmptyState
                icon={ShoppingCart}
                title="Aucune recommandation à traiter"
                description="Chaque recommandation de la dernière analyse a été commandée ou ignorée. Les suivantes arriveront avec la prochaine analyse."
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
                    title="Priorité"
                    options={PRIORITY_OPTIONS}
                    selected={priorities}
                    onSelectedChange={(values) => state.setAll("priorite", values)}
                  />
                  <DataTableFacetedFilter
                    title="Fournisseur"
                    options={supplierOptions}
                    selected={supplierIds}
                    onSelectedChange={(values) => state.setAll("fournisseur", values)}
                  />
                  <DataTableFacetedFilter
                    title="Classe ABC"
                    options={ABC_OPTIONS}
                    selected={abcClasses}
                    onSelectedChange={(values) => state.setAll("abc", values)}
                  />
                  <DataTableFacetedFilter
                    title="Échéance"
                    options={DUE_OPTIONS}
                    selected={due}
                    onSelectedChange={(values) => state.setAll("echeance", values)}
                  />
                  <DataTableFacetedFilter
                    title="État"
                    options={STATUS_OPTIONS}
                    selected={statuses}
                    onSelectedChange={(values) => state.setAll("etat", values)}
                  />
                </>
              }
            />
          )}
        />
        {count !== undefined ? (
          <p className="sr-only" aria-live="polite">
            {hasFilters
              ? `${countLabel(count, "recommandation", "", true)} correspondant aux filtres.`
              : `${countLabel(count, "recommandation", "", true)} à traiter.`}
          </p>
        ) : null}
      </section>
      <p className="text-xs text-pretty text-muted-foreground">
        Estimations calculées à partir des prévisions, pas des garanties.{" "}
        <ReplenishmentTerm term="reorderPoint">Point de commande</ReplenishmentTerm> = demande
        pendant le délai +{" "}
        <ReplenishmentTerm term="safetyStock">stock de sécurité</ReplenishmentTerm>; quantité au
        moins égale à l&apos;<ReplenishmentTerm term="eoq">EOQ</ReplenishmentTerm>.
      </p>
      <RecommendationSheet
        id={openId}
        today={today}
        onClose={() => state.update({ recommandation: null }, { resetPage: false })}
        onOrder={(rec) => setOrdering([rec])}
        onDismiss={(rec) => setDismissing(rec)}
      />
      {ordering ? (
        <CreateOrdersDialog
          key={ordering.map((rec) => rec.id).join("-")}
          recommendations={ordering}
          open
          onClose={() => setOrdering(null)}
          onCreated={() => {
            setSelected({});
            state.update({ recommandation: null }, { resetPage: false });
          }}
        />
      ) : null}
      <DismissDialog
        recommendation={dismissing}
        onClose={() => setDismissing(null)}
        onDismissed={() => {
          setSelected((current) => {
            const next = { ...current };
            if (dismissing) delete next[String(dismissing.id)];
            return next;
          });
          state.update({ recommandation: null }, { resetPage: false });
        }}
      />
    </div>
  );
}
