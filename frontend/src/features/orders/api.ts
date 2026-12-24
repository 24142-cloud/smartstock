import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { dashboardKeys } from "@/features/dashboard/api";
import { alertKeys, notificationKeys } from "@/features/alerts/api";
import { catalogKeys } from "@/features/catalog/api";
import { movementKeys } from "@/features/movements/api";
import { api, ApiError, unwrap, type Schemas } from "@/lib/api/client";

export type PurchaseOrder = Schemas["PurchaseOrder"];
export type PurchaseOrderDetail = Schemas["PurchaseOrderDetail"];
export type PurchaseOrderLine = Schemas["PurchaseOrderLine"];
export type OrderStatus = Schemas["OrderStatusEnum"];
export type OrderCreateBody = Schemas["PurchaseOrderCreateRequest"];
export type OrderUpdateBody = Schemas["PatchedPurchaseOrderUpdateRequest"];
export type ReceiveBody = Schemas["ReceiveRequest"];
export type SupplyEntry = Schemas["SupplyEntry"];
export type LeadTimeStats = Schemas["LeadTimeStats"];

/** An order still waiting for goods: it can be received or cancelled. */
export const isOpen = (status: OrderStatus) =>
  status === "PENDING" || status === "PARTIALLY_RECEIVED";

export type OrderFilters = {
  search?: string;
  status?: string[];
  supplier?: number[];
  /** Product ids (the schema types this method filter as text). */
  product?: string[];
  overdue?: boolean;
  date_from?: string;
  date_to?: string;
  ordering?: string;
  page: number;
  page_size: number;
};

export type SupplyFilters = { page: number; page_size: number; ordering?: string };

export const orderKeys = {
  all: ["orders"] as const,
  list: (filters: OrderFilters) => [...orderKeys.all, "list", filters] as const,
  detail: (id: number) => [...orderKeys.all, "detail", id] as const,
  supplyHistory: (supplierId: number, filters: SupplyFilters) =>
    [...orderKeys.all, "supply", supplierId, filters] as const,
  leadTime: (supplierId: number) => [...orderKeys.all, "lead-time", supplierId] as const,
};

const noRetryOn404 = (count: number, error: unknown) =>
  !(error instanceof ApiError && error.status === 404) && count < 1;

export function useOrders(filters: OrderFilters) {
  return useQuery({
    queryKey: orderKeys.list(filters),
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/v1/purchase-orders/", { params: { query: filters }, signal })),
    placeholderData: keepPreviousData,
  });
}

export function useOrder(id: number | null) {
  return useQuery({
    queryKey: orderKeys.detail(id ?? 0),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/purchase-orders/{id}/", {
          params: { path: { id: id ?? 0 } },
          signal,
        }),
      ),
    enabled: id !== null,
    retry: noRetryOn404,
  });
}

/** Entries received from a supplier, most recent first (supplier page). */
export function useSupplyHistory(supplierId: number, filters: SupplyFilters) {
  return useQuery({
    queryKey: orderKeys.supplyHistory(supplierId, filters),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/suppliers/{id}/supply-history/", {
          params: { path: { id: supplierId }, query: filters },
          signal,
        }),
      ),
    placeholderData: keepPreviousData,
  });
}

/** Measured lead time over the last 12 months (nothing loaded without a supplier). */
export function useLeadTimeStats(supplierId: number | null) {
  return useQuery({
    queryKey: orderKeys.leadTime(supplierId ?? 0),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/suppliers/{id}/lead-time-stats/", {
          params: { path: { id: supplierId ?? 0 } },
          signal,
        }),
      ),
    enabled: supplierId !== null,
  });
}

/**
 * After an order write: the orders, and everything a reception changes — products (stock,
 * quantity on order), suppliers (pending orders), movements, alerts and the bell.
 */
function useInvalidateAfterOrder() {
  const client = useQueryClient();
  return () =>
    Promise.all(
      [
        orderKeys.all,
        catalogKeys.all,
        movementKeys.all,
        alertKeys.all,
        notificationKeys.all,
        dashboardKeys.all,
      ].map((queryKey) => client.invalidateQueries({ queryKey })),
    );
}

export function useCreateOrder() {
  const invalidate = useInvalidateAfterOrder();
  return useMutation({
    mutationFn: async (body: OrderCreateBody) =>
      unwrap(await api.POST("/api/v1/purchase-orders/", { body })),
    onSuccess: invalidate,
  });
}

export function useUpdateOrder() {
  const invalidate = useInvalidateAfterOrder();
  return useMutation({
    mutationFn: async ({ id, body }: { id: number; body: OrderUpdateBody }) =>
      unwrap(await api.PATCH("/api/v1/purchase-orders/{id}/", { params: { path: { id } }, body })),
    onSuccess: invalidate,
  });
}

export function useReceiveOrder() {
  const invalidate = useInvalidateAfterOrder();
  return useMutation({
    mutationFn: async ({ id, body }: { id: number; body: ReceiveBody }) =>
      unwrap(
        await api.POST("/api/v1/purchase-orders/{id}/receive/", { params: { path: { id } }, body }),
      ),
    onSuccess: invalidate,
  });
}

export function useCancelOrder() {
  const invalidate = useInvalidateAfterOrder();
  return useMutation({
    mutationFn: async ({ id, reason }: { id: number; reason: string }) =>
      unwrap(
        await api.POST("/api/v1/purchase-orders/{id}/cancel/", {
          params: { path: { id } },
          body: { reason },
        }),
      ),
    onSuccess: invalidate,
  });
}
