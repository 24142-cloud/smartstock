import type { RowData, VisibilityState } from "@tanstack/react-table";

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
    /**
     * `low`: hidden below 1366 px wide unless the user shows it in « Colonnes ».
     * Done in CSS, so the server render already has the right columns (no layout shift).
     */
    priority?: "low";
    /** Kept visible on the right edge while the table scrolls sideways (row actions). */
    pin?: "right";
  }
}

export const PAGE_SIZE_OPTIONS = [10, 25, 50, 100] as const;

/** Below this width, `priority: "low"` columns are hidden by default. */
export const WIDE_QUERY = "(min-width: 1366px)";
/** CSS for a low-priority column the user has not shown or hidden explicitly. */
export const LOW_PRIORITY_CLASS = "max-[1365px]:hidden";

type ColumnLike = { id: string; columnDef: { meta?: { priority?: "low" } } };

/**
 * Whether a column is on screen: the user's choice in « Colonnes » if there is one,
 * otherwise hidden when it is low priority and the screen is narrow.
 */
export function isColumnShown(
  column: ColumnLike,
  visibility: VisibilityState,
  wide: boolean,
): boolean {
  const choice = visibility[column.id];
  if (choice !== undefined) return choice;
  return column.columnDef.meta?.priority !== "low" || wide;
}

/** The responsive class of a rendered column (none once the user has chosen). */
export function responsiveClass(column: ColumnLike, visibility: VisibilityState) {
  return column.columnDef.meta?.priority === "low" && visibility[column.id] === undefined
    ? LOW_PRIORITY_CLASS
    : undefined;
}
