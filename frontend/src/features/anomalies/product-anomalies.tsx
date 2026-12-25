"use client";

import type { ColumnDef, PaginationState } from "@tanstack/react-table";
import { ShieldCheck } from "lucide-react";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import { DataTable } from "@/components/data-table/data-table";
import { EmptyState } from "@/components/states/empty-state";
import { RiskBadge, StatusBadge } from "@/components/status-badge";
import { formatDateTime } from "@/lib/format";

import { useAnomalies, type Anomaly } from "./api";
import { ANOMALY_KINDS, STATUS_TONE, ScoreBar } from "./labels";

/** The product page's « Anomalies » tab: every anomaly of the product, latest first. */
export function ProductAnomalies({ productId }: { productId: number }) {
  const router = useRouter();
  const [pagination, setPagination] = useState<PaginationState>({ pageIndex: 0, pageSize: 10 });
  const query = useAnomalies({
    product: [productId],
    ordering: "-occurred_at",
    page: pagination.pageIndex + 1,
    page_size: pagination.pageSize,
  });

  const columns = useMemo<ColumnDef<Anomaly>[]>(
    () => [
      {
        id: "occurred_at",
        header: "Date",
        cell: ({ row }) => (
          <span className="whitespace-nowrap tabular-nums">
            {formatDateTime(row.original.occurred_at)}
          </span>
        ),
        meta: { label: "Date", className: "w-36" },
      },
      {
        id: "kind",
        header: "Ce qui s'est passé",
        cell: ({ row }) => (
          <div className="max-w-xl min-w-0 leading-tight">
            <p className="truncate font-medium">{ANOMALY_KINDS[row.original.kind].label}</p>
            <p className="truncate text-xs text-muted-foreground" title={row.original.explanation}>
              {row.original.explanation}
            </p>
          </div>
        ),
        meta: { label: "Type" },
      },
      {
        id: "risk",
        header: "Risque",
        cell: ({ row }) => <RiskBadge level={row.original.risk_level} />,
        meta: { label: "Risque", className: "w-32" },
      },
      {
        id: "score",
        header: "Score",
        cell: ({ row }) => <ScoreBar score={row.original.score} level={row.original.risk_level} />,
        meta: { label: "Score", className: "w-32", priority: "low" },
      },
      {
        id: "status",
        header: "Vérification",
        cell: ({ row }) => (
          <StatusBadge tone={STATUS_TONE[row.original.status]}>
            {row.original.status_display}
          </StatusBadge>
        ),
        meta: { label: "Vérification", className: "w-36" },
      },
    ],
    [],
  );

  return (
    <DataTable
      label="Anomalies du produit"
      columns={columns}
      data={query.data?.results ?? []}
      getRowId={(anomaly) => String(anomaly.id)}
      rowCount={query.data?.count ?? 0}
      pagination={pagination}
      onPaginationChange={setPagination}
      onRowClick={(anomaly) => router.push(`/anomalies/${anomaly.id}`)}
      isLoading={query.isPending}
      isError={query.isError}
      onRetry={() => void query.refetch()}
      emptyState={
        <EmptyState
          icon={ShieldCheck}
          title="Aucune anomalie pour ce produit"
          description="Les mouvements suspects détectés chaque nuit sur ce produit apparaîtront ici."
        />
      }
    />
  );
}
