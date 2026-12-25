import type { Column } from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ChevronsUpDown } from "lucide-react";

import { cn } from "@/lib/utils";

/** Header label; sortable columns become a button that cycles ascending → descending. */
export function DataTableColumnHeader<TData, TValue>({
  column,
  title,
}: {
  column: Column<TData, TValue>;
  title: React.ReactNode;
}) {
  const alignRight = column.columnDef.meta?.align === "right";
  if (!column.getCanSort()) {
    return <span>{title}</span>;
  }
  const sorted = column.getIsSorted();
  const Icon = sorted === "asc" ? ArrowUp : sorted === "desc" ? ArrowDown : ChevronsUpDown;

  return (
    <button
      type="button"
      onClick={column.getToggleSortingHandler()}
      className={cn(
        "-mx-1.5 inline-flex h-7 items-center gap-1 rounded-md px-1.5 transition-colors duration-200 outline-none hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring",
        alignRight && "flex-row-reverse",
        sorted && "text-foreground",
      )}
    >
      {title}
      <Icon
        className={cn("size-3.5", sorted ? "opacity-100" : "opacity-50")}
        strokeWidth={1.5}
        aria-hidden
      />
    </button>
  );
}
