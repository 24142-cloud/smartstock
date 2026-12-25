"use client";

import type { Table } from "@tanstack/react-table";
import { Columns3, ListFilter, Search, X } from "lucide-react";

import { useMediaQuery } from "@/hooks/use-media-query";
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
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

import { isColumnShown, WIDE_QUERY } from "./types";

export type FilterChip = { id: string; label: string; onRemove: () => void };

/**
 * One row: search and filters on the left, actions (export) and « Colonnes » on the right.
 * Sized by the toolbar's own width (container queries), so it works in any layout:
 * - from 66rem the filter buttons are inline; below, they collapse into one « Filtres »
 *   button that shows the same filters in a popover;
 * - below 48rem the action labels go to screen readers only (icon buttons).
 * Active filters are listed under it as removable chips, with « Réinitialiser ».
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
  /** Leave out both for a list without text search. */
  search?: string;
  onSearchChange?: (value: string) => void;
  searchPlaceholder?: string;
  filters?: React.ReactNode;
  chips?: FilterChip[];
  onReset?: () => void;
  /** Buttons on the right. Wrap their text in `ToolbarLabel` so it collapses on phones. */
  actions?: React.ReactNode;
}) {
  const wide = useMediaQuery(WIDE_QUERY);
  const visibility = table.getState().columnVisibility;
  const hideable = table.getAllLeafColumns().filter((column) => column.getCanHide());

  return (
    <div className="@container flex flex-col gap-3 border-b border-border p-3">
      <div className="flex items-center gap-2">
        {onSearchChange ? (
          <div className="relative min-w-0 flex-1 @[66rem]:max-w-70">
            <Search
              className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
              strokeWidth={1.5}
              aria-hidden
            />
            <Input
              type="search"
              value={search ?? ""}
              onChange={(event) => onSearchChange(event.target.value)}
              placeholder={searchPlaceholder}
              aria-label={searchPlaceholder.replace(/…$/, "")}
              className="rounded-full pl-9"
            />
          </div>
        ) : null}
        {filters ? (
          <>
            <div className="hidden items-center gap-2 @[66rem]:flex">{filters}</div>
            <Popover>
              <PopoverTrigger asChild>
                <Button variant="outline" className="@[66rem]:hidden">
                  <ListFilter className="text-muted-foreground" strokeWidth={1.5} aria-hidden />
                  <ToolbarLabel>Filtres</ToolbarLabel>
                  {chips.length > 0 ? (
                    <span className="flex h-5 min-w-5 items-center justify-center rounded-sm bg-primary/10 px-1 text-xs text-primary tabular-nums">
                      {chips.length}
                      <span className="sr-only"> actifs</span>
                    </span>
                  ) : null}
                </Button>
              </PopoverTrigger>
              <PopoverContent align="start" className="w-60 p-2">
                <div className="flex flex-col gap-1.5 *:w-full *:justify-start">{filters}</div>
              </PopoverContent>
            </Popover>
          </>
        ) : null}
        <div className="ml-auto flex shrink-0 items-center gap-2">
          {actions}
          {hideable.length > 0 ? (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline">
                  <Columns3 className="text-muted-foreground" strokeWidth={1.5} aria-hidden />
                  <ToolbarLabel>Colonnes</ToolbarLabel>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-52">
                <DropdownMenuLabel>Colonnes affichées</DropdownMenuLabel>
                <DropdownMenuSeparator />
                {hideable.map((column) => {
                  const shown = isColumnShown(column, visibility, wide);
                  return (
                    <DropdownMenuCheckboxItem
                      key={column.id}
                      checked={shown}
                      // An explicit choice, so it overrides the narrow-screen default.
                      onCheckedChange={() => column.toggleVisibility(!shown)}
                      onSelect={(event) => event.preventDefault()}
                    >
                      {column.columnDef.meta?.label ?? column.id}
                    </DropdownMenuCheckboxItem>
                  );
                })}
              </DropdownMenuContent>
            </DropdownMenu>
          ) : null}
        </div>
      </div>
      {chips.length > 0 ? (
        <div className="flex flex-wrap items-center gap-1.5">
          <ul className="flex flex-wrap items-center gap-1.5" aria-label="Filtres actifs">
            {chips.map((chip) => (
              <li key={chip.id}>
                <span className="inline-flex h-6 items-center gap-1 rounded-full bg-muted pr-0.5 pl-2.5 text-xs">
                  {chip.label}
                  <button
                    type="button"
                    onClick={chip.onRemove}
                    aria-label={`Retirer le filtre ${chip.label}`}
                    className="flex size-5 items-center justify-center rounded-full text-muted-foreground transition-colors duration-200 outline-none hover:bg-background hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <X className="size-3" strokeWidth={2} aria-hidden />
                  </button>
                </span>
              </li>
            ))}
          </ul>
          {onReset ? (
            <Button variant="ghost" size="sm" onClick={onReset}>
              Réinitialiser
            </Button>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

/** Button text that becomes screen-reader-only when the toolbar is narrow (phones). */
export function ToolbarLabel({ children }: { children: React.ReactNode }) {
  return <span className="sr-only @3xl:not-sr-only">{children}</span>;
}
