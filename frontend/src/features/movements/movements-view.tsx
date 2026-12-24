"use client";

import { ArrowLeftRight, Download, Loader2, Plus } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { DataTable } from "@/components/data-table/data-table";
import { DataTableFacetedFilter } from "@/components/data-table/faceted-filter";
import { PeriodFilter, periodLabel } from "@/components/data-table/period-filter";
import { DataTableToolbar, ToolbarLabel, type FilterChip } from "@/components/data-table/toolbar";
import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/states/empty-state";
import { Button } from "@/components/ui/button";
import { fetchAllPages, useProductOptions } from "@/features/catalog/api";
import { idsFrom, useTableUrlState } from "@/hooks/use-table-url-state";
import { messageOf } from "@/lib/api/client";
import { downloadFile } from "@/lib/csv";
import { countLabel, formatQuantity } from "@/lib/format";

import {
  loadMovements,
  MOVEMENT_TYPES,
  OUT_REASONS,
  useMovementAuthors,
  useMovements,
  type MovementFilters,
} from "./api";
import { MOVEMENT_SORTABLE, movementColumns } from "./movement-columns";
import { movementsToCsv } from "./movements-csv";
import { useMovementSheet } from "./movement-sheet";

const TYPE_OPTIONS = Object.entries(MOVEMENT_TYPES).map(([value, label]) => ({ value, label }));
const REASON_OPTIONS = Object.entries(OUT_REASONS).map(([value, label]) => ({ value, label }));
const DAY = /^\d{4}-\d{2}-\d{2}$/;

/** « Mouvements »: every entry, exit and adjustment, filtered, searchable, exportable. */
export function MovementsView() {
  const state = useTableUrlState(MOVEMENT_SORTABLE);
  const openMovement = useMovementSheet();
  const products = useProductOptions();
  const authors = useMovementAuthors();
  const [exporting, setExporting] = useState(false);

  const types = state.getAll("type");
  const reasons = state.getAll("motif");
  const productIds = state.getAll("produit");
  const authorIds = state.getAll("utilisateur");
  const from = state.params.get("du") ?? undefined;
  const to = state.params.get("au") ?? undefined;
  const period = {
    from: from && DAY.test(from) ? from : undefined,
    to: to && DAY.test(to) ? to : undefined,
  };

  const filters: MovementFilters = {
    search: state.query,
    movement_type: types.length > 0 ? types : undefined,
    reason: reasons.length > 0 ? reasons : undefined,
    product: idsFrom(productIds),
    created_by: idsFrom(authorIds),
    date_from: period.from,
    date_to: period.to,
    ordering: state.ordering,
    page: state.page,
    page_size: state.pageSize,
  };
  const query = useMovements(filters);

  const productOptions = (products.data ?? []).map((product) => ({
    value: String(product.id),
    label: product.name,
  }));
  const authorOptions = (authors.data ?? []).map((author) => ({
    value: String(author.id),
    label: author.full_name,
  }));
  const labelOf = (options: { value: string; label: string }[], value: string) =>
    options.find((option) => option.value === value)?.label ?? value;

  const chipsOf = (key: string, values: string[], options: { value: string; label: string }[]) =>
    values.map((value) => ({
      id: `${key}-${value}`,
      label: labelOf(options, value),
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
    ...chipsOf("type", types, TYPE_OPTIONS),
    ...chipsOf("motif", reasons, REASON_OPTIONS),
    ...chipsOf("produit", productIds, productOptions),
    ...chipsOf("utilisateur", authorIds, authorOptions),
  ];

  const exportCsv = async () => {
    setExporting(true);
    try {
      const movements = await fetchAllPages((page) =>
        loadMovements({ ...filters, page, page_size: 100 }),
      );
      const day = new Date().toISOString().slice(0, 10);
      downloadFile(movementsToCsv(movements), `mouvements-${day}.csv`, "text/csv;charset=utf-8");
      toast.success("Export prêt", {
        description: `${formatQuantity(movements.length)} ${movements.length > 1 ? "mouvements" : "mouvement"} dans le fichier CSV.`,
      });
    } catch (error) {
      toast.error("Export impossible", { description: messageOf(error) });
    } finally {
      setExporting(false);
    }
  };

  const columns = useMemo(() => movementColumns({ withProduct: true }), []);
  const count = query.data?.count;
  const hasFilters = Boolean(filters.search) || chips.length > 0;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Mouvements"
        description={
          count === undefined
            ? "Toutes les entrées, sorties et ajustements de stock, du plus récent au plus ancien."
            : `${countLabel(count, "mouvement")}${hasFilters && count > 0 ? " correspondant aux filtres" : ""}.`
        }
        actions={
          <Button onClick={() => openMovement()}>
            <Plus strokeWidth={1.5} aria-hidden />
            Nouveau mouvement
          </Button>
        }
      />
      <DataTable
        label="Mouvements de stock"
        columns={columns}
        data={query.data?.results ?? []}
        getRowId={(movement) => String(movement.id)}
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
              icon={ArrowLeftRight}
              title="Aucun mouvement pour ces critères"
              description="Élargissez la période, modifiez la recherche ou retirez des filtres."
              action={
                <Button variant="outline" onClick={state.reset}>
                  Réinitialiser les filtres
                </Button>
              }
            />
          ) : (
            <EmptyState
              icon={ArrowLeftRight}
              title="Aucun mouvement pour l'instant"
              description="Enregistrez une entrée pour donner du stock à un produit : elle apparaîtra ici."
              action={
                <Button variant="outline" onClick={() => openMovement({ type: "IN" })}>
                  <Plus strokeWidth={1.5} aria-hidden />
                  Enregistrer une entrée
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
            searchPlaceholder="Produit, référence ou commentaire…"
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
                  title="Type"
                  options={TYPE_OPTIONS}
                  selected={types}
                  onSelectedChange={(values) => state.setAll("type", values)}
                />
                <DataTableFacetedFilter
                  title="Motif"
                  options={REASON_OPTIONS}
                  selected={reasons}
                  onSelectedChange={(values) => state.setAll("motif", values)}
                />
                <DataTableFacetedFilter
                  title="Produit"
                  options={productOptions}
                  selected={productIds}
                  onSelectedChange={(values) => state.setAll("produit", values)}
                />
                <DataTableFacetedFilter
                  title="Saisi par"
                  options={authorOptions}
                  selected={authorIds}
                  onSelectedChange={(values) => state.setAll("utilisateur", values)}
                />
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
    </div>
  );
}
