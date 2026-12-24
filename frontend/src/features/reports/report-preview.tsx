"use client";

import type { UseQueryResult } from "@tanstack/react-query";

import { ErrorState } from "@/components/states/error-state";
import { StockStatusBadge, type StockStatus } from "@/components/status-badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  EMPTY,
  NBSP,
  formatAmount,
  formatCurrency,
  formatDate,
  formatDateTime,
  formatOneDecimal,
  formatQuantity,
} from "@/lib/format";
import { cn } from "@/lib/utils";

import {
  problemOf,
  type Report,
  type ReportColumn,
  type ReportTable,
  type ReportValueKind,
} from "./api";

const NUMERIC: ReportValueKind[] = ["int", "signed_int", "money", "decimal", "percent"];
const STOCK_STATUSES = new Set<string>(["ok", "low", "out"]);

/** A value as the files print it: fr-FR numbers, amounts without currency, labels. */
export function formatCell(
  value: unknown,
  kind: ReportValueKind,
  choices?: Record<string, string> | null,
) {
  if (value === null || value === undefined || value === "") return EMPTY;
  switch (kind) {
    case "int":
      return formatQuantity(value as number);
    case "signed_int": {
      const number = Number(value);
      return `${number > 0 ? "+" : number < 0 ? "−" : ""}${formatQuantity(Math.abs(number))}`;
    }
    case "money":
      return formatAmount(value as string);
    case "decimal":
      return formatOneDecimal(value as string);
    case "percent":
      // One decimal, like the files: « 10,0 % ».
      return `${formatOneDecimal(Number(value) * 100)}${NBSP}%`;
    case "date":
      return formatDate(`${String(value)}T12:00:00Z`);
    case "datetime":
      return formatDateTime(value as string);
    case "choice":
      return choices?.[String(value)] ?? String(value);
    default:
      return String(value);
  }
}

function headerOf(column: ReportColumn, currency: string) {
  return column.kind === "money" ? `${column.label} (${currency})` : column.label;
}

function Cell({ value, column }: { value: unknown; column: ReportColumn }) {
  if (column.kind === "choice" && column.key === "status" && STOCK_STATUSES.has(String(value))) {
    return <StockStatusBadge status={value as StockStatus} />;
  }
  const text = formatCell(value, column.kind, column.choices);
  return <span className={cn(text === EMPTY && "text-muted-foreground")}>{text}</span>;
}

/** A report table: the same columns and rows as the file. */
function PreviewTable({
  table,
  currency,
  caption,
  tall = false,
}: {
  table: ReportTable;
  currency: string;
  caption: string;
  tall?: boolean;
}) {
  if (table.rows.length === 0) {
    return <p className="py-6 text-sm text-muted-foreground">{table.empty}</p>;
  }
  return (
    <div
      className={cn("overflow-auto rounded-lg border border-border", tall && "max-h-[520px]")}
      tabIndex={0}
      role="region"
      aria-label={caption}
    >
      <table className="w-full border-collapse text-table">
        <caption className="sr-only">{caption}</caption>
        <thead className="sticky top-0 z-10 bg-muted">
          <tr>
            {table.columns.map((column) => (
              <th
                key={column.key}
                scope="col"
                className={cn(
                  "h-10 px-3 text-left text-xs font-semibold whitespace-nowrap text-foreground",
                  NUMERIC.includes(column.kind) && "text-right",
                )}
              >
                {headerOf(column, currency)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {table.rows.map((row, index) => (
            <tr key={index} className="border-t border-border">
              {table.columns.map((column) => (
                <td
                  key={column.key}
                  className={cn(
                    "h-10 px-3 align-middle",
                    (!tall || column.kind !== "text") && "whitespace-nowrap",
                    tall && column.kind === "text" && "min-w-48",
                    NUMERIC.includes(column.kind) && "text-right whitespace-nowrap tabular-nums",
                    column.kind === "code" && "font-mono text-xs whitespace-nowrap",
                    column.kind === "datetime" && "whitespace-nowrap tabular-nums",
                  )}
                >
                  <Cell value={row[column.key]} column={column} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function totalText(value: unknown, kind: ReportValueKind) {
  return kind === "money" ? formatCurrency(value as string) : formatCell(value, kind);
}

function PreviewSkeleton() {
  return (
    <div className="flex flex-col gap-6 p-6" aria-busy="true" aria-label="Chargement de l'aperçu">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {Array.from({ length: 4 }, (_, index) => (
          <Skeleton key={index} className="h-[68px] rounded-lg" />
        ))}
      </div>
      <div className="flex flex-col gap-2">
        {Array.from({ length: 8 }, (_, index) => (
          <Skeleton key={index} className="h-10 rounded-md" />
        ))}
      </div>
    </div>
  );
}

/** The preview of a report: totals, summary tables, then the main table and its notes. */
export function ReportPreview({ query }: { query: UseQueryResult<Report> }) {
  if (query.isPending) return <PreviewSkeleton />;
  if (query.isError) {
    return (
      <ErrorState
        title="Aperçu impossible"
        description={problemOf(query.error)}
        onRetry={() => void query.refetch()}
      />
    );
  }
  const report = query.data;
  const table = report.table;
  const sections = report.sections.filter((section) => section.rows.length > 0);

  return (
    <div
      className={cn("flex flex-col gap-6 p-6 transition-opacity", query.isFetching && "opacity-60")}
    >
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {report.totals.map((total) => (
          <div key={total.key} className="rounded-lg bg-muted px-4 py-3">
            <dt className="text-xs text-foreground/70">{total.label}</dt>
            <dd
              className={cn(
                "mt-1 font-bold tabular-nums",
                totalText(total.value, total.kind).length > 14 ? "text-base" : "text-lg",
              )}
            >
              {totalText(total.value, total.kind)}
            </dd>
          </div>
        ))}
      </dl>

      {sections.length > 0 ? (
        <div className={cn("grid gap-6", sections.length > 1 && "min-[1600px]:grid-cols-2")}>
          {sections.map((section) => (
            <section key={section.key} className="flex flex-col gap-3">
              <h3 className="text-sm font-bold">{section.title}</h3>
              <PreviewTable table={section} currency={report.currency} caption={section.title} />
            </section>
          ))}
        </div>
      ) : null}

      <section className="flex flex-col gap-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h3 className="text-sm font-bold">
            {table.title} ({formatQuantity(table.row_count)})
          </h3>
          {table.rows_truncated ? (
            <p className="text-xs text-muted-foreground">
              Aperçu des {formatQuantity(table.rows.length)} premières lignes sur{" "}
              {formatQuantity(table.row_count)} ; le fichier les contient toutes.
            </p>
          ) : null}
        </div>
        <PreviewTable table={table} currency={report.currency} caption={table.title} tall />
      </section>

      {report.notes.length > 0 ? (
        <ul className="flex flex-col gap-1 text-xs text-muted-foreground">
          {report.notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
