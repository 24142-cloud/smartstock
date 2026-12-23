import type { Table } from "@tanstack/react-table";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useId } from "react";

import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { formatQuantity } from "@/lib/format";

import { PAGE_SIZE_OPTIONS } from "./types";

/** « 1–25 sur 60 » for the current page; « 0 résultat » when empty. */
export function rangeLabel(pageIndex: number, pageSize: number, total: number): string {
  if (total === 0) return "0 résultat";
  const from = pageIndex * pageSize + 1;
  const to = Math.min(total, (pageIndex + 1) * pageSize);
  return `${formatQuantity(from)}–${formatQuantity(to)} sur ${formatQuantity(total)}`;
}

export function DataTablePagination<TData>({ table }: { table: Table<TData> }) {
  const sizeId = useId();
  const { pageIndex, pageSize } = table.getState().pagination;
  const total = table.getRowCount();

  return (
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 border-t border-border px-3 py-2.5 text-xs text-muted-foreground">
      <p data-numeric aria-live="polite">
        {rangeLabel(pageIndex, pageSize, total)}
      </p>
      <div className="flex items-center gap-4">
        <div className="flex items-center gap-2">
          <label htmlFor={sizeId} className="whitespace-nowrap">
            Lignes par page
          </label>
          <Select
            value={String(pageSize)}
            onValueChange={(value) => table.setPageSize(Number(value))}
          >
            <SelectTrigger id={sizeId} size="sm" className="w-18">
              {/* Explicit text: visible before Radix has registered the items. */}
              <SelectValue>{pageSize}</SelectValue>
            </SelectTrigger>
            <SelectContent align="end">
              {PAGE_SIZE_OPTIONS.map((size) => (
                <SelectItem key={size} value={String(size)}>
                  {size}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="flex items-center gap-1">
          <Button
            variant="outline"
            size="icon-sm"
            onClick={() => table.previousPage()}
            disabled={!table.getCanPreviousPage()}
            aria-label="Page précédente"
          >
            <ChevronLeft strokeWidth={1.75} />
          </Button>
          <Button
            variant="outline"
            size="icon-sm"
            onClick={() => table.nextPage()}
            disabled={!table.getCanNextPage()}
            aria-label="Page suivante"
          >
            <ChevronRight strokeWidth={1.75} />
          </Button>
        </div>
      </div>
    </div>
  );
}
