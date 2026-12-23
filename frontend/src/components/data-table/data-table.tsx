"use client";

import {
  flexRender,
  getCoreRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type OnChangeFn,
  type PaginationState,
  type SortingState,
  type Table as TanstackTable,
  type VisibilityState,
} from "@tanstack/react-table";
import { useState } from "react";

import { ErrorState } from "@/components/states/error-state";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";

import { DataTablePagination } from "./pagination";
import "./types";

type DataTableProps<TData> = {
  /** Accessible name of the table (« Produits »). */
  label: string;
  // TanStack column definitions mix value types per column.
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  columns: ColumnDef<TData, any>[];
  data: TData[];
  getRowId?: (row: TData) => string;
  /**
   * Total number of rows on the server. When given, `data` is one page and sorting /
   * pagination are done by the API (state mirrored in the URL); otherwise in the browser.
   */
  rowCount?: number;
  pagination?: PaginationState;
  onPaginationChange?: OnChangeFn<PaginationState>;
  sorting?: SortingState;
  onSortingChange?: OnChangeFn<SortingState>;
  columnVisibility?: VisibilityState;
  onColumnVisibilityChange?: OnChangeFn<VisibilityState>;
  isLoading?: boolean;
  isError?: boolean;
  onRetry?: () => void;
  /** Shown instead of rows when there is nothing to display. */
  emptyState: React.ReactNode;
  toolbar?: (table: TanstackTable<TData>) => React.ReactNode;
};

/** The shared table: sorting, pagination, column visibility, loading / empty / error states. */
export function DataTable<TData>({
  label,
  columns,
  data,
  getRowId,
  rowCount,
  pagination: controlledPagination,
  onPaginationChange,
  sorting: controlledSorting,
  onSortingChange,
  columnVisibility: controlledVisibility,
  onColumnVisibilityChange,
  isLoading = false,
  isError = false,
  onRetry,
  emptyState,
  toolbar,
}: DataTableProps<TData>) {
  const [ownPagination, setOwnPagination] = useState<PaginationState>({
    pageIndex: 0,
    pageSize: 25,
  });
  const [ownSorting, setOwnSorting] = useState<SortingState>([]);
  const [ownVisibility, setOwnVisibility] = useState<VisibilityState>({});
  const serverSide = rowCount !== undefined;

  // eslint-disable-next-line react-hooks/incompatible-library -- TanStack Table is not memoizable by the React Compiler.
  const table = useReactTable({
    data,
    columns,
    getRowId,
    rowCount,
    state: {
      pagination: controlledPagination ?? ownPagination,
      sorting: controlledSorting ?? ownSorting,
      columnVisibility: controlledVisibility ?? ownVisibility,
    },
    onPaginationChange: onPaginationChange ?? setOwnPagination,
    onSortingChange: onSortingChange ?? setOwnSorting,
    onColumnVisibilityChange: onColumnVisibilityChange ?? setOwnVisibility,
    manualPagination: serverSide,
    manualSorting: serverSide,
    autoResetPageIndex: false,
    // Every column sorts ascending first, numbers included.
    sortDescFirst: false,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: serverSide ? undefined : getSortedRowModel(),
    getPaginationRowModel: serverSide ? undefined : getPaginationRowModel(),
  });

  const visibleColumns = table.getVisibleLeafColumns();
  const { pageSize } = table.getState().pagination;
  const rows = table.getRowModel().rows;

  return (
    <div className="overflow-hidden rounded-xl border border-border bg-card">
      {toolbar?.(table)}
      <Table aria-label={label} aria-busy={isLoading || undefined}>
        <TableHeader>
          {table.getHeaderGroups().map((headerGroup) => (
            <TableRow key={headerGroup.id} className="hover:bg-transparent">
              {headerGroup.headers.map((header) => {
                const meta = header.column.columnDef.meta;
                const sorted = header.column.getIsSorted();
                return (
                  <TableHead
                    key={header.id}
                    aria-sort={
                      sorted === "asc" ? "ascending" : sorted === "desc" ? "descending" : undefined
                    }
                    className={cn(meta?.align === "right" && "text-right", meta?.className)}
                  >
                    {header.isPlaceholder
                      ? null
                      : flexRender(header.column.columnDef.header, header.getContext())}
                  </TableHead>
                );
              })}
            </TableRow>
          ))}
        </TableHeader>
        <TableBody>
          {isLoading ? (
            Array.from({ length: pageSize }, (_, index) => (
              <TableRow key={index} data-testid="skeleton-row" className="hover:bg-transparent">
                {visibleColumns.map((column) => (
                  <TableCell
                    key={column.id}
                    className={cn(
                      column.columnDef.meta?.align === "right" && "text-right",
                      column.columnDef.meta?.className,
                    )}
                  >
                    <Skeleton
                      className={cn(
                        "h-4",
                        column.columnDef.meta?.align === "right" ? "ml-auto w-12" : "w-3/4",
                      )}
                    />
                  </TableCell>
                ))}
              </TableRow>
            ))
          ) : isError ? (
            <TableRow className="hover:bg-transparent">
              <TableCell colSpan={visibleColumns.length} className="h-auto p-0 whitespace-normal">
                <ErrorState onRetry={onRetry} />
              </TableCell>
            </TableRow>
          ) : rows.length === 0 ? (
            <TableRow className="hover:bg-transparent">
              <TableCell colSpan={visibleColumns.length} className="h-auto p-0 whitespace-normal">
                {emptyState}
              </TableCell>
            </TableRow>
          ) : (
            rows.map((row) => (
              <TableRow key={row.id} data-state={row.getIsSelected() ? "selected" : undefined}>
                {row.getVisibleCells().map((cell) => {
                  const meta = cell.column.columnDef.meta;
                  return (
                    <TableCell
                      key={cell.id}
                      className={cn(
                        meta?.align === "right" && "text-right tabular-nums",
                        meta?.className,
                      )}
                    >
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </TableCell>
                  );
                })}
              </TableRow>
            ))
          )}
        </TableBody>
      </Table>
      <DataTablePagination table={table} />
    </div>
  );
}
