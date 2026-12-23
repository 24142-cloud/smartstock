"use client";

import type { OnChangeFn, PaginationState, SortingState } from "@tanstack/react-table";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useListParams } from "./use-list-params";

const DEFAULT_PAGE_SIZE = 25;

/**
 * The state of a server-side table, kept in the URL (bookmarkable, shareable):
 * `q` search (debounced 300 ms), `tri` ordering, `page` / `taille` pagination, and
 * multi-value filters as repeated params (`?categorie=1&categorie=4`).
 *
 * `sortable` maps table column ids to the API's `ordering` fields.
 */
export function useTableUrlState(sortable: Record<string, string>) {
  const router = useRouter();
  const pathname = usePathname();
  const { params, update } = useListParams();

  const query = params.get("q") ?? "";
  const [search, setSearch] = useState(query);
  useEffect(() => {
    if (search === query) return;
    const timer = setTimeout(() => update({ q: search.trim() || null }), 300);
    return () => clearTimeout(timer);
  }, [search, query, update]);

  const ordering = params.get("tri") ?? undefined;
  const page = Number(params.get("page") ?? 1) || 1;
  const pageSize = Number(params.get("taille") ?? DEFAULT_PAGE_SIZE) || DEFAULT_PAGE_SIZE;

  const sorting: SortingState = useMemo(() => {
    if (!ordering) return [];
    const field = ordering.replace(/^-/, "");
    const id = Object.entries(sortable).find(([, apiField]) => apiField === field)?.[0];
    return id ? [{ id, desc: ordering.startsWith("-") }] : [];
  }, [ordering, sortable]);

  const pagination: PaginationState = { pageIndex: page - 1, pageSize };

  const onSortingChange: OnChangeFn<SortingState> = (updater) => {
    const next = typeof updater === "function" ? updater(sorting) : updater;
    const first = next[0];
    update({ tri: first ? `${first.desc ? "-" : ""}${sortable[first.id]}` : null });
  };

  const onPaginationChange: OnChangeFn<PaginationState> = (updater) => {
    const next = typeof updater === "function" ? updater(pagination) : updater;
    update(
      {
        page: next.pageIndex > 0 ? String(next.pageIndex + 1) : null,
        taille: next.pageSize !== DEFAULT_PAGE_SIZE ? String(next.pageSize) : null,
      },
      { resetPage: false },
    );
  };

  const getAll = useCallback((key: string) => params.getAll(key), [params]);

  /** Replaces every value of a multi-value filter (and goes back to page 1). */
  const setAll = (key: string, values: string[]) => {
    const next = new URLSearchParams(params.toString());
    next.delete(key);
    next.delete("page");
    for (const value of values) next.append(key, value);
    const queryString = next.toString();
    router.replace(queryString ? `${pathname}?${queryString}` : pathname, { scroll: false });
  };

  const reset = () => {
    setSearch("");
    router.replace(pathname, { scroll: false });
  };

  return {
    params,
    update,
    search,
    setSearch,
    query: query || undefined,
    ordering,
    page,
    pageSize,
    sorting,
    pagination,
    onSortingChange,
    onPaginationChange,
    getAll,
    setAll,
    reset,
  };
}

/** Ids from repeated URL values, ignoring anything that is not a positive integer. */
export function idsFrom(values: string[]): number[] | undefined {
  const ids = values.filter((value) => /^\d+$/.test(value)).map(Number);
  return ids.length > 0 ? ids : undefined;
}
