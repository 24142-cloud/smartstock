import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { alertKeys, notificationKeys } from "@/features/alerts/api";
import { catalogKeys } from "@/features/catalog/api";
import { dashboardKeys } from "@/features/dashboard/api";
import { orderKeys } from "@/features/orders/api";
import { api, unwrap, type Schemas } from "@/lib/api/client";

import { analyticsKeys } from "../analytics/api";

export type Recommendation = Schemas["Recommendation"];
export type RecommendationSummary = Schemas["RecommendationSummary"];
export type Simulation = Schemas["Simulation"];
export type CreateOrdersBody = Schemas["CreateOrdersRequest"];
export type CreateOrderItem = CreateOrdersBody["items"][number];
export type Priority = Recommendation["priority"];
export type RecommendationStatus = Recommendation["status"];

export type RecommendationFilters = {
  search?: string;
  status?: string[];
  priority?: string[];
  supplier?: number[];
  abc_class?: string[];
  due_before?: string;
  within_budget?: boolean;
  product?: number[];
  ordering?: string;
  page: number;
  page_size: number;
};

export const recommendationKeys = {
  all: () => [...analyticsKeys.all, "recommendations"] as const,
  summary: () => [...recommendationKeys.all(), "summary"] as const,
  list: (filters: RecommendationFilters) => [...recommendationKeys.all(), "list", filters] as const,
  product: (productId: number) => [...recommendationKeys.all(), "product", productId] as const,
  detail: (id: number) => [...recommendationKeys.all(), "detail", id] as const,
};

export function useRecommendationSummary() {
  return useQuery({
    queryKey: recommendationKeys.summary(),
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/v1/analytics/recommendations/summary/", { signal })),
  });
}

export function useRecommendations(filters: RecommendationFilters, enabled = true) {
  return useQuery({
    queryKey: recommendationKeys.list(filters),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/analytics/recommendations/", {
          params: { query: filters },
          signal,
        }),
      ),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useRecommendation(id: number | null) {
  return useQuery({
    queryKey: recommendationKeys.detail(id ?? 0),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/analytics/recommendations/{id}/", {
          params: { path: { id: id ?? 0 } },
          signal,
        }),
      ),
    enabled: id !== null,
  });
}

/** The product's recommendation in the latest run, whatever its state (`null`: none). */
export function useProductRecommendation(productId: number | null) {
  return useQuery({
    queryKey: recommendationKeys.product(productId ?? 0),
    queryFn: async ({ signal }) => {
      const page = unwrap(
        await api.GET("/api/v1/analytics/recommendations/", {
          params: {
            query: {
              product: [productId ?? 0],
              status: ["OPEN", "ORDERED", "DISMISSED"],
              page_size: 1,
            },
          },
          signal,
        }),
      );
      return page.results[0] ?? null;
    },
    enabled: productId !== null,
  });
}

/**
 * After a decision: the recommendations, and what an order changes — orders, products
 * (quantity on order), alerts (their open recommendation), the bell and the dashboard.
 */
function useInvalidateAfterDecision() {
  const client = useQueryClient();
  return () =>
    Promise.all(
      [
        recommendationKeys.all(),
        orderKeys.all,
        catalogKeys.all,
        alertKeys.all,
        notificationKeys.all,
        dashboardKeys.all,
      ].map((queryKey) => client.invalidateQueries({ queryKey })),
    );
}

export function useCreateOrdersFromRecommendations() {
  const invalidate = useInvalidateAfterDecision();
  return useMutation({
    mutationFn: async (body: CreateOrdersBody) =>
      unwrap(await api.POST("/api/v1/analytics/recommendations/create-orders/", { body })),
    onSuccess: invalidate,
    // A 409 means the list changed under the user: show it again as it is now.
    onError: invalidate,
  });
}

export function useDismissRecommendation() {
  const invalidate = useInvalidateAfterDecision();
  return useMutation({
    mutationFn: async ({ id, reason }: { id: number; reason: string }) =>
      unwrap(
        await api.POST("/api/v1/analytics/recommendations/{id}/dismiss/", {
          params: { path: { id } },
          body: { reason },
        }),
      ),
    onSuccess: invalidate,
  });
}
