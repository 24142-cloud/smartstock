"use client";

import type { PaginationState, SortingState } from "@tanstack/react-table";
import { ArrowLeftRight, Plus } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";

import { StockLevelChart } from "@/components/charts/stock-level-chart";
import { DataTable } from "@/components/data-table/data-table";
import { DataTableFacetedFilter } from "@/components/data-table/faceted-filter";
import { SegmentedControl } from "@/components/segmented-control";
import { EmptyState } from "@/components/states/empty-state";
import { ErrorState } from "@/components/states/error-state";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { ProductDetail } from "@/features/catalog/api";
import { formatQuantity } from "@/lib/format";

import { MOVEMENT_TYPES, useProductMovements, useStockHistory } from "./api";
import { MOVEMENT_SORTABLE, movementColumns } from "./movement-columns";
import { useMovementSheet } from "./movement-sheet";

/** « 1 jour », « 0 jour », « 12 jours » (French: plural from 2). */
function dayCount(count: number): string {
  return `${formatQuantity(count)} ${count > 1 ? "jours" : "jour"}`;
}

const PERIODS = [
  { value: "91", label: "3 mois" },
  { value: "182", label: "6 mois" },
  { value: "365", label: "12 mois" },
  { value: "548", label: "18 mois" },
] as const;
type PeriodValue = (typeof PERIODS)[number]["value"];

const TYPE_OPTIONS = Object.entries(MOVEMENT_TYPES).map(([value, label]) => ({ value, label }));

function units(count: number) {
  return `${formatQuantity(count)} ${count > 1 ? "unités" : "unité"}`;
}

/** « Niveau de stock »: end-of-day stock with the seuil minimal, over a chosen period. */
export function StockLevelCard({ product }: { product: ProductDetail }) {
  const [days, setDays] = useState<PeriodValue>("182");
  const history = useStockHistory(product.id, Number(days));
  const points = history.data?.points ?? [];
  const lowest = points.reduce<number | null>(
    (min, point) => (min === null || point.quantity < min ? point.quantity : min),
    null,
  );
  const daysBelow = points.filter((point) => point.quantity <= product.min_threshold).length;
  const summary =
    points.length === 0
      ? "Niveau de stock : aucune donnée sur la période."
      : `Niveau de stock sur ${dayCount(points.length)} : ${units(points.at(-1)?.quantity ?? 0)} aujourd'hui, au plus bas ${units(lowest ?? 0)}, ${dayCount(daysBelow)} au seuil minimal (${formatQuantity(product.min_threshold)}) ou en dessous.`;

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <CardTitle className="text-headline font-bold">Niveau de stock</CardTitle>
          <p className="text-sm text-muted-foreground">
            {history.data && points.length > 0
              ? `Stock en fin de journée. ${daysBelow === 0 ? "Jamais" : dayCount(daysBelow)} au seuil minimal ou en dessous sur la période.`
              : "Stock en fin de journée, reconstitué depuis les mouvements."}
          </p>
        </div>
        <SegmentedControl
          label="Période du graphique"
          options={PERIODS}
          value={days}
          onValueChange={setDays}
        />
      </CardHeader>
      <CardContent>
        {history.isError ? (
          <ErrorState onRetry={() => void history.refetch()} />
        ) : (
          <StockLevelChart
            points={points}
            minThreshold={history.data?.min_threshold ?? product.min_threshold}
            reorderPoint={history.data?.reorder_point}
            summary={summary}
          />
        )}
      </CardContent>
    </Card>
  );
}

/** The « Mouvements » tab: this product's history, newest first, filterable by type. */
export function ProductMovements({ product }: { product: ProductDetail }) {
  const openMovement = useMovementSheet();
  const [types, setTypes] = useState<string[]>([]);
  const [pagination, setPagination] = useState<PaginationState>({ pageIndex: 0, pageSize: 25 });
  const [sorting, setSorting] = useState<SortingState>([]);
  const first = sorting[0];
  const query = useProductMovements(product.id, {
    movement_type: types.length > 0 ? types : undefined,
    ordering: first ? `${first.desc ? "-" : ""}${MOVEMENT_SORTABLE[first.id]}` : undefined,
    page: pagination.pageIndex + 1,
    page_size: pagination.pageSize,
  });
  const columns = useMemo(() => movementColumns({ withProduct: false }), []);

  return (
    <DataTable
      label={`Mouvements de ${product.name}`}
      columns={columns}
      data={query.data?.results ?? []}
      getRowId={(movement) => String(movement.id)}
      rowCount={query.data?.count ?? 0}
      pagination={pagination}
      onPaginationChange={setPagination}
      sorting={sorting}
      onSortingChange={setSorting}
      isLoading={query.isPending}
      isError={query.isError}
      onRetry={() => void query.refetch()}
      emptyState={
        types.length > 0 ? (
          <EmptyState
            icon={ArrowLeftRight}
            title="Aucun mouvement de ce type"
            description="Retirez le filtre pour voir tout l'historique du produit."
            action={
              <Button variant="outline" onClick={() => setTypes([])}>
                Retirer le filtre
              </Button>
            }
          />
        ) : (
          <EmptyState
            icon={ArrowLeftRight}
            title="Aucun mouvement pour ce produit"
            description="Sa première entrée de stock apparaîtra ici."
            action={
              product.is_active ? (
                <Button
                  variant="outline"
                  onClick={() => openMovement({ type: "IN", productId: product.id })}
                >
                  <Plus strokeWidth={1.5} aria-hidden />
                  Enregistrer une entrée
                </Button>
              ) : undefined
            }
          />
        )
      }
      toolbar={() => (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border p-3">
          <DataTableFacetedFilter
            title="Type"
            options={TYPE_OPTIONS}
            selected={types}
            onSelectedChange={(values) => {
              setTypes(values);
              setPagination((current) => ({ ...current, pageIndex: 0 }));
            }}
          />
          <Button variant="ghost" asChild>
            <Link href={`/mouvements?produit=${product.id}`}>
              Ouvrir dans l&apos;historique des mouvements
            </Link>
          </Button>
        </div>
      )}
    />
  );
}
