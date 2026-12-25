"use client";

import { useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Activity, ChevronDown, Loader2, Play } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";

import { DataTableColumnHeader } from "@/components/data-table/column-header";
import { DataTable } from "@/components/data-table/data-table";
import { DataTableFacetedFilter } from "@/components/data-table/faceted-filter";
import { DataTableToolbar, type FilterChip } from "@/components/data-table/toolbar";
import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/states/empty-state";
import { ValuePill } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useTableUrlState } from "@/hooks/use-table-url-state";
import { messageOf } from "@/lib/api/client";
import { useSession } from "@/lib/auth/session";
import { countLabel, EMPTY, formatDateTime } from "@/lib/format";

import {
  invalidateAnalyticsResults,
  isActive,
  RUN_MODULES,
  RUN_STATUSES,
  useRun,
  useRuns,
  useTriggerRun,
  type AnalyticsRun,
  type LaunchableModule,
} from "./api";
import { RunSheet } from "./run-sheet";
import { formatDuration, RunStatusBadge, triggeredByLabel } from "./runs";

const SORTABLE: Record<string, string> = { created_at: "created_at" };
const MODULE_OPTIONS = (["ALL", "ABC_XYZ", "FORECAST", "REPLENISHMENT"] as const).map((value) => ({
  value,
  label: RUN_MODULES[value],
}));
const STATUS_OPTIONS = (["QUEUED", "RUNNING", "SUCCESS", "FAILED"] as const).map((value) => ({
  value,
  label: RUN_STATUSES[value],
}));

function runColumns(open: (run: AnalyticsRun) => void): ColumnDef<AnalyticsRun>[] {
  return [
    {
      id: "created_at",
      header: ({ column }) => <DataTableColumnHeader column={column} title="Date" />,
      cell: ({ row }) => (
        <div className="leading-tight whitespace-nowrap">
          <p className="tabular-nums">{formatDateTime(row.original.created_at)}</p>
          <p className="text-xs text-muted-foreground tabular-nums">n° {row.original.id}</p>
        </div>
      ),
      enableHiding: false,
      meta: { label: "Date", className: "w-40" },
    },
    {
      id: "module",
      header: "Module",
      enableSorting: false,
      cell: ({ row }) => <span className="font-medium">{row.original.module_display}</span>,
      meta: { label: "Module", className: "w-48" },
    },
    {
      id: "status",
      header: "Statut",
      enableSorting: false,
      cell: ({ row }) => (
        <span className="inline-flex items-center gap-1.5">
          {isActive(row.original) ? (
            <Loader2 className="size-3.5 animate-spin text-muted-foreground" aria-hidden />
          ) : null}
          <RunStatusBadge status={row.original.status} />
        </span>
      ),
      meta: { label: "Statut", className: "w-32" },
    },
    {
      id: "triggered_by",
      header: "Lancée par",
      enableSorting: false,
      cell: ({ row }) =>
        row.original.triggered_by ? (
          row.original.triggered_by.full_name
        ) : (
          <span className="text-muted-foreground">{triggeredByLabel(row.original)}</span>
        ),
      meta: { label: "Lancée par", className: "w-40" },
    },
    {
      id: "duration",
      header: "Durée",
      enableSorting: false,
      cell: ({ row }) =>
        row.original.duration_seconds === null ? (
          <span className="text-muted-foreground">{EMPTY}</span>
        ) : (
          <ValuePill>{formatDuration(row.original.duration_seconds)}</ValuePill>
        ),
      meta: { label: "Durée", align: "right", className: "w-24" },
    },
    {
      id: "summary",
      header: "Résumé",
      enableSorting: false,
      cell: ({ row }) => {
        const text = row.original.summary_text;
        if (!text) {
          return (
            <span className="text-muted-foreground">
              {isActive(row.original) ? "Calcul en cours…" : EMPTY}
            </span>
          );
        }
        return (
          <Tooltip>
            <TooltipTrigger asChild>
              <span
                tabIndex={0}
                className={
                  row.original.status === "FAILED"
                    ? "line-clamp-2 text-destructive outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    : "line-clamp-2 outline-none focus-visible:ring-2 focus-visible:ring-ring"
                }
              >
                {text}
              </span>
            </TooltipTrigger>
            <TooltipContent className="max-w-80 text-pretty">{text}</TooltipContent>
          </Tooltip>
        );
      },
      meta: { label: "Résumé", className: "max-w-[26rem]" },
    },
    {
      id: "details",
      header: () => <span className="sr-only">Détails</span>,
      cell: ({ row }) => (
        <Button
          variant="ghost"
          size="sm"
          aria-label={`Détails : ${row.original.module_display}, n° ${row.original.id}`}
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

/** Toast and refreshed pages when a run launched from this page finishes. */
function useFinishedRunToast(id: number | null, onDone: () => void) {
  const queryClient = useQueryClient();
  const run = useRun(id).data;
  const announced = useRef<number | null>(null);
  useEffect(() => {
    if (!run || isActive(run) || announced.current === run.id) return;
    announced.current = run.id;
    if (run.status === "SUCCESS") {
      toast.success(`Analyse terminée en ${formatDuration(run.duration_seconds)}`, {
        description: run.summary_text || undefined,
      });
      invalidateAnalyticsResults(queryClient);
    } else {
      toast.error("Analyse échouée", { description: run.error || undefined });
      void queryClient.invalidateQueries({ queryKey: ["analytics", "runs"] });
    }
    onDone();
  }, [run, queryClient, onDone]);
}

/**
 * « Analyses »: the history of the analytics runs, followed live while one is running.
 * An administrateur launches one module or the whole chain; a gestionnaire reads.
 */
export function AnalysesView() {
  const isAdmin = useSession().role === "ADMIN";
  const state = useTableUrlState(SORTABLE);
  const trigger = useTriggerRun();
  const [tracked, setTracked] = useState<number | null>(null);

  const modules = state.getAll("module");
  const statuses = state.getAll("statut");
  const scheduled = state.params.get("planifiees") === "1";
  const runParam = Number(state.params.get("execution"));
  const openId = Number.isInteger(runParam) && runParam > 0 ? runParam : null;

  const query = useRuns({
    module: modules.length > 0 ? modules : undefined,
    status: statuses.length > 0 ? statuses : undefined,
    scheduled: scheduled ? true : undefined,
    ordering: state.ordering,
    page: state.page,
    page_size: state.pageSize,
  });
  // Any run still queued or running, whatever the filters (one module at a time).
  const active = useRuns({ status: ["QUEUED", "RUNNING"], page: 1, page_size: 1 });
  const activeRun = active.data?.results[0];
  const busy = trigger.isPending || Boolean(activeRun);

  useFinishedRunToast(tracked ?? activeRun?.id ?? null, () => setTracked(null));

  const launch = (module: LaunchableModule) =>
    trigger.mutate(module, {
      onSuccess: (run) => {
        setTracked(run.id);
        toast.success("Analyse lancée", {
          description: `${run.module_display}, exécution n° ${run.id}. Le statut se met à jour automatiquement.`,
        });
        void active.refetch();
      },
      onError: (error) => toast.error("Lancement impossible", { description: messageOf(error) }),
    });

  const { update } = state;
  const columns = useMemo(
    () => runColumns((run) => update({ execution: String(run.id) }, { resetPage: false })),
    [update],
  );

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
    ...chipsOf("module", modules, MODULE_OPTIONS),
    ...chipsOf("statut", statuses, STATUS_OPTIONS),
    ...(scheduled
      ? [
          {
            id: "planifiees",
            label: "Planifiées",
            onRemove: () => state.update({ planifiees: null }),
          },
        ]
      : []),
  ];
  const count = query.data?.count;
  const hasFilters = chips.length > 0;

  const actions = isAdmin ? (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="outline" disabled={busy}>
            Lancer un module
            <ChevronDown strokeWidth={1.5} aria-hidden />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-60">
          <DropdownMenuItem onSelect={() => launch("ABC_XYZ")}>
            Classification ABC/XYZ seule
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => launch("FORECAST")}>Prévisions seules</DropdownMenuItem>
          <DropdownMenuItem onSelect={() => launch("REPLENISHMENT")}>
            Réapprovisionnement seul
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => launch("ANOMALIES")}>
            Détection d&apos;anomalies seule
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <Button disabled={busy} onClick={() => launch("ALL")}>
        {trigger.isPending ? (
          <Loader2 className="animate-spin" aria-hidden />
        ) : (
          <Play strokeWidth={1.5} aria-hidden />
        )}
        Lancer toutes les analyses
      </Button>
    </>
  ) : null;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Analyses"
        description={
          activeRun ? (
            <span role="status">
              {activeRun.module_display} : {RUN_STATUSES[activeRun.status].toLowerCase()} (exécution
              n° {activeRun.id}). {isAdmin ? "Un nouveau lancement sera possible à la fin." : null}
            </span>
          ) : isAdmin ? (
            "Les calculs tournent en arrière-plan, chaque nuit à 02:00 si l'analyse nocturne est activée, ou à la demande."
          ) : (
            "Les calculs tournent chaque nuit à 02:00, ou à la demande d'un administrateur. Vous consultez l'historique."
          )
        }
        actions={actions}
      />
      <DataTable
        label="Historique des analyses"
        columns={columns}
        data={query.data?.results ?? []}
        getRowId={(run) => String(run.id)}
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
              icon={Activity}
              title="Aucune analyse pour ces critères"
              description="Retirez des filtres pour voir tout l'historique."
              action={
                <Button variant="outline" onClick={state.reset}>
                  Réinitialiser les filtres
                </Button>
              }
            />
          ) : (
            <EmptyState
              icon={Activity}
              title="Aucune analyse lancée"
              description={
                isAdmin
                  ? "Lancez toutes les analyses pour obtenir la classification ABC/XYZ."
                  : "Les analyses apparaîtront ici après le premier calcul nocturne."
              }
            />
          )
        }
        toolbar={(table) => (
          <DataTableToolbar
            table={table}
            chips={chips}
            onReset={state.reset}
            filters={
              <>
                <DataTableFacetedFilter
                  title="Module"
                  options={MODULE_OPTIONS}
                  selected={modules}
                  onSelectedChange={(values) => state.setAll("module", values)}
                />
                <DataTableFacetedFilter
                  title="Statut"
                  options={STATUS_OPTIONS}
                  selected={statuses}
                  onSelectedChange={(values) => state.setAll("statut", values)}
                />
                <Button
                  variant={scheduled ? "secondary" : "outline"}
                  aria-pressed={scheduled}
                  onClick={() => state.update({ planifiees: scheduled ? null : "1" })}
                >
                  Planifiées
                </Button>
              </>
            }
          />
        )}
      />
      {count !== undefined ? (
        <p className="sr-only" aria-live="polite">
          {countLabel(count, "analyse")}.
        </p>
      ) : null}
      <RunSheet id={openId} onClose={() => update({ execution: null }, { resetPage: false })} />
    </div>
  );
}
