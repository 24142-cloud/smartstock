import type { RowData } from "@tanstack/react-table";

declare module "@tanstack/react-table" {
  // Column options read by DataTable (type parameters are required by the declaration).
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  interface ColumnMeta<TData extends RowData, TValue> {
    /** Name shown in the column visibility menu. */
    label?: string;
    /** Numbers are right-aligned. */
    align?: "left" | "right";
    /** Extra classes for the header and body cells (widths, truncation). */
    className?: string;
  }
}

export const PAGE_SIZE_OPTIONS = [10, 25, 50, 100] as const;
