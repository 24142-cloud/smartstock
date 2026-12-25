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
  type RowSelectionState,
  type SortingState,
  type Table as TanstackTable,
  type VisibilityState,
} from "@tanstack/react-table";
import { useEffect, useRef, useState } from "react";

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
import { responsiveClass } from "./types";

/** Pinned cells: a solid background, and an edge while rows scroll underneath. */
// Header cells are already sticky on the material: they only need the right edge.
const PINNED_HEAD_CLASS = "right-0 z-[3]";
// Body cells: opaque, and the row hover carried onto the pinned cell.
const PINNED_BODY_CLASS =
  "sticky right-0 z-[1] bg-card group-hover/row:bg-[color-mix(in_srgb,var(--card),var(--foreground)_4%)]";
// A 1 px pseudo-element: collapsed table borders and cell shadows do not paint on sticky cells.
const PINNED_SCROLLING_CLASS =
  "before:pointer-events-none before:absolute before:inset-y-0 before:left-0 before:w-px before:bg-border before:shadow-[-4px_0_8px_rgb(0_0_0/0.14)] dark:before:shadow-[-4px_0_8px_rgb(0_0_0/0.6)]";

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
  /** Selected rows by id (`getRowId`); selection is on when `onRowSelectionChange` is given. */
  rowSelection?: RowSelectionState;
  onRowSelectionChange?: OnChangeFn<RowSelectionState>;
  /** Which rows can be selected (default: every row). */
  canSelectRow?: (row: TData) => boolean;
  /**
   * A click on a row (outside its links, buttons and checkboxes) opens it. The keyboard
   * path is a button or link inside the row: this only widens the mouse target.
   */
  onRowClick?: (row: TData) => void;
};

const INTERACTIVE = "a, button, input, label, [role=checkbox], [role=menuitem]";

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
  rowSelection,
  onRowSelectionChange,
  canSelectRow,
  onRowClick,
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
      rowSelection: rowSelection ?? {},
    },
    enableRowSelection:
      onRowSelectionChange === undefined
        ? false
        : canSelectRow
          ? (row) => canSelectRow(row.original)
          : true,
    onRowSelectionChange,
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
  const { columnVisibility } = table.getState();
  const rows = table.getRowModel().rows;
  const scrolling = useHasHiddenRightEdge();

  /** Alignment, width, responsive and pinning classes shared by header and body cells. */
  const cellClass = (column: (typeof visibleColumns)[number], part: "head" | "body" = "body") => {
    const meta = column.columnDef.meta;
    const pinned = meta?.pin === "right";
    return cn(
      meta?.align === "right" && "text-right",
      meta?.className,
      responsiveClass(column, columnVisibility),
      pinned && (part === "head" ? PINNED_HEAD_CLASS : PINNED_BODY_CLASS),
      pinned && scrolling.hidden && PINNED_SCROLLING_CLASS,
    );
  };

  return (
    // No overflow-hidden here: it would stop the sticky header.
    <div ref={scrolling.ref} className="rounded-xl bg-card shadow-card">
      {toolbar?.(table)}
      <Table
        aria-label={label}
        aria-busy={isLoading || undefined}
        // Below 1280 px the table scrolls sideways. From 1280 px the columns fit, so the box
        // stays open and the header sticks under the top bar, unless the user shows enough
        // columns to overflow: then it scrolls sideways too.
        containerClassName={cn(
          "max-xl:overflow-x-auto",
          scrolling.overflows ? "xl:overflow-x-auto" : "xl:overflow-x-visible",
        )}
      >
        <TableHeader
          // A sticky cell sticks inside its scroll box: in a box that scrolls sideways, the
          // top-bar offset would slide the header over the first rows. There the header
          // drops its vertical offset (the pinned actions cell still sticks to the right).
          className={cn("max-xl:[&_th]:top-auto", scrolling.overflows && "[&_th]:top-auto")}
        >
          {table.getHeaderGroups().map((headerGroup) => (
            <TableRow key={headerGroup.id} className="hover:bg-transparent">
              {headerGroup.headers.map((header) => {
                const sorted = header.column.getIsSorted();
                return (
                  <TableHead
                    key={header.id}
                    aria-sort={
                      sorted === "asc" ? "ascending" : sorted === "desc" ? "descending" : undefined
                    }
                    className={cellClass(header.column, "head")}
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
                  <TableCell key={column.id} className={cellClass(column)}>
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
              <TableRow
                key={row.id}
                data-state={row.getIsSelected() ? "selected" : undefined}
                className={onRowClick ? "cursor-pointer" : undefined}
                onClick={
                  onRowClick
                    ? (event) => {
                        const target = event.target as HTMLElement;
                        if (target.closest(INTERACTIVE)) return;
                        onRowClick(row.original);
                      }
                    : undefined
                }
              >
                {row.getVisibleCells().map((cell) => (
                  <TableCell key={cell.id} className={cellClass(cell.column)}>
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </TableCell>
                ))}
              </TableRow>
            ))
          )}
        </TableBody>
      </Table>
      <DataTablePagination table={table} />
    </div>
  );
}

/**
 * Whether the table is wider than its box (`overflows`), and whether it is not scrolled to
 * the right end (`hidden`): the pinned column then gets an edge, so rows visibly slide
 * under it.
 */
function useHasHiddenRightEdge() {
  const ref = useRef<HTMLDivElement>(null);
  const [state, setState] = useState({ overflows: false, hidden: false });

  useEffect(() => {
    const box = ref.current?.querySelector<HTMLElement>('[data-slot="table-container"]');
    if (!box) return;
    const update = () => {
      const overflows = box.scrollWidth > box.clientWidth + 1;
      const hidden = overflows && box.scrollLeft + box.clientWidth < box.scrollWidth - 1;
      setState((current) =>
        current.overflows === overflows && current.hidden === hidden
          ? current
          : { overflows, hidden },
      );
    };
    update();
    box.addEventListener("scroll", update, { passive: true });
    const observer = new ResizeObserver(update);
    observer.observe(box);
    // The table itself resizes when columns, rows or pages change.
    if (box.firstElementChild) observer.observe(box.firstElementChild);
    return () => {
      box.removeEventListener("scroll", update);
      observer.disconnect();
    };
  }, []);

  return { ref, ...state };
}
