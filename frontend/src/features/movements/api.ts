import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { dashboardKeys } from "@/features/dashboard/api";
import { alertKeys, notificationKeys } from "@/features/alerts/api";
import { catalogKeys } from "@/features/catalog/api";
import { api, unwrap, type Schemas } from "@/lib/api/client";

export type Movement = Schemas["Movement"];
export type MovementType = Schemas["MovementTypeEnum"];
export type OutReason = Schemas["ReasonEnum"];
export type MovementBody = Schemas["MovementCreateRequest"];
export type StockHistory = Schemas["StockHistory"];
export type MovementAuthor = Schemas["UserRef"];

export const MOVEMENT_TYPES: Record<MovementType, string> = {
  IN: "Entrée",
  OUT: "Sortie",
  ADJUSTMENT: "Ajustement",
};

export const OUT_REASONS: Record<OutReason, string> = {
  SALE: "Vente",
  INTERNAL_USE: "Usage interne",
  LOSS: "Perte ou casse",
  RETURN_TO_SUPPLIER: "Retour fournisseur",
};

export type MovementFilters = {
  search?: string;
  movement_type?: string[];
  reason?: string[];
  product?: number[];
  created_by?: number[];
  date_from?: string;
  date_to?: string;
  ordering?: string;
  page: number;
  page_size: number;
};

export const movementKeys = {
  all: ["movements"] as const,
  list: (filters: MovementFilters) => [...movementKeys.all, "list", filters] as const,
  product: (id: number, filters: MovementFilters) =>
    [...movementKeys.all, "product", id, filters] as const,
  history: (id: number, days: number) => [...movementKeys.all, "history", id, days] as const,
  authors: () => [...movementKeys.all, "authors"] as const,
};

export async function loadMovements(filters: MovementFilters, signal?: AbortSignal) {
  return unwrap(await api.GET("/api/v1/movements/", { params: { query: filters }, signal }));
}

export function useMovements(filters: MovementFilters) {
  return useQuery({
    queryKey: movementKeys.list(filters),
    queryFn: ({ signal }) => loadMovements(filters, signal),
    placeholderData: keepPreviousData,
  });
}

export function useProductMovements(id: number, filters: MovementFilters) {
  return useQuery({
    queryKey: movementKeys.product(id, filters),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/products/{id}/movements/", {
          params: { path: { id }, query: filters },
          signal,
        }),
      ),
    placeholderData: keepPreviousData,
  });
}

/** End-of-day stock over `days` days, with the product's threshold. */
export function useStockHistory(id: number, days: number) {
  return useQuery({
    queryKey: movementKeys.history(id, days),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/products/{id}/stock-history/", {
          params: { path: { id }, query: { days } },
          signal,
        }),
      ),
  });
}

/** Users who recorded movements: options of the « Saisi par » filter (both roles). */
export function useMovementAuthors() {
  return useQuery({
    queryKey: movementKeys.authors(),
    queryFn: async ({ signal }) => unwrap(await api.GET("/api/v1/movements/authors/", { signal })),
    staleTime: 60_000,
  });
}

/**
 * Records a movement. On success the product (detail, lists, ⌘K), the movements, the
 * stock history, the alerts and the bell are refreshed — never updated optimistically.
 */
export function useRecordMovement() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (body: MovementBody) =>
      unwrap(await api.POST("/api/v1/movements/", { body })),
    onSuccess: () =>
      Promise.all(
        [
          catalogKeys.all,
          movementKeys.all,
          alertKeys.all,
          notificationKeys.all,
          dashboardKeys.all,
        ].map((queryKey) => client.invalidateQueries({ queryKey })),
      ),
  });
}
