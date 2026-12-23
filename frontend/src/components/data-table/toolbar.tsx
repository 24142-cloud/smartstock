"use client";

import type { Table } from "@tanstack/react-table";
import { Columns3, Search, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";

export type FilterChip = { id: string; label: string; onRemove: () => void };

/**
 * Search (280 px), filter popovers, active filters as removable chips, « Réinitialiser »,
 * column visibility and extra actions (export) on the right.
 */
export function DataTableToolbar<TData>({
  table,
  search,
  onSearchChange,
  searchPlaceholder = "Rechercher…",
  filters,
  chips = [],
  onReset,
  actions,
}: {
  table: Table<TData>;
  search: string;
  onSearchChange: (value: string) => void;
  searchPlaceholder?: string;
  filters?: React.ReactNode;
  chips?: FilterChip[];
  onReset?: () => void;
  actions?: React.ReactNode;
}) {
  const hideable = table.getAllLeafColumns().filter((column) => column.getCanHide());
  const canReset = search.length > 0 || chips.length > 0;

  return (
    <div className="flex flex-col gap-3 border-b border-border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-70">
          <Search
            className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
            strokeWidth={1.75}
            aria-hidden
          />
          <Input
            type="search"
            value={search}
            onChange={(event) => onSearchChange(event.target.value)}
            placeholder={searchPlaceholder}
            aria-label={searchPlaceholder.replace(/…$/, "")}
            className="pl-9"
          />
        </div>
        {filters}
        {canReset && onReset ? (
          <Button variant="ghost" onClick={onReset}>
            Réinitialiser
          </Button>
        ) : null}
        <div className="ml-auto flex items-center gap-2">
          {actions}
          {hideable.length > 0 ? (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline">
                  <Columns3 className="text-muted-foreground" strokeWidth={1.75} aria-hidden />
                  Colonnes
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-52">
                <DropdownMenuLabel>Colonnes affichées</DropdownMenuLabel>
                <DropdownMenuSeparator />
                {hideable.map((column) => (
                  <DropdownMenuCheckboxItem
                    key={column.id}
                    checked={column.getIsVisible()}
                    onCheckedChange={(value) => column.toggleVisibility(Boolean(value))}
                    onSelect={(event) => event.preventDefault()}
                  >
                    {column.columnDef.meta?.label ?? column.id}
                  </DropdownMenuCheckboxItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          ) : null}
        </div>
      </div>
      {chips.length > 0 ? (
        <ul className="flex flex-wrap items-center gap-1.5" aria-label="Filtres actifs">
          {chips.map((chip) => (
            <li key={chip.id}>
              <span className="inline-flex h-6 items-center gap-1 rounded-md border border-border bg-muted pr-0.5 pl-2 text-xs">
                {chip.label}
                <button
                  type="button"
                  onClick={chip.onRemove}
                  aria-label={`Retirer le filtre ${chip.label}`}
                  className="flex size-5 items-center justify-center rounded-sm text-muted-foreground transition-colors duration-150 outline-none hover:bg-background hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <X className="size-3" strokeWidth={2} aria-hidden />
                </button>
              </span>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
