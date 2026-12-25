import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { ApiError, api, unwrap, type Schemas } from "@/lib/api/client";

import { analyticsKeys } from "../analytics/api";

export type ForecastOverviewItem = Schemas["ForecastOverviewItem"];
export type ForecastSummary = Schemas["ForecastSummary"];
export type ProductForecast = Schemas["ProductForecast"];
export type TrendDirection = NonNullable<ForecastOverviewItem["trend_direction"]>;

export type ForecastOverviewFilters = {
  search?: string;
  abc_class?: string[];
  xyz_class?: string[];
  demand_profile?: string[];
  is_low_confidence?: boolean;
  trend?: string[];
  ordering?: string;
  page: number;
  page_size: number;
};

export const forecastKeys = {
  all: () => [...analyticsKeys.all, "forecasts"] as const,
  summary: () => [...forecastKeys.all(), "summary"] as const,
  overview: (filters: ForecastOverviewFilters) =>
    [...forecastKeys.all(), "overview", filters] as const,
  product: (id: number, historyWeeks: number) =>
    [...forecastKeys.all(), "product", id, historyWeeks] as const,
};

export function useForecastSummary() {
  return useQuery({
    queryKey: forecastKeys.summary(),
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/v1/analytics/forecasts/summary/", { signal })),
  });
}

export function useForecastOverview(filters: ForecastOverviewFilters, enabled = true) {
  return useQuery({
    queryKey: forecastKeys.overview(filters),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/analytics/forecasts/overview/", {
          params: { query: filters },
          signal,
        }),
      ),
    placeholderData: keepPreviousData,
    enabled,
  });
}

/** The forecast page of one product; 404 = no forecast for it yet (not an error). */
export function useProductForecast(productId: number | null, historyWeeks = 52) {
  return useQuery({
    queryKey: forecastKeys.product(productId ?? 0, historyWeeks),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/analytics/forecasts/by-product/{product_id}/", {
          params: {
            path: { product_id: String(productId ?? 0) },
            query: { history_weeks: historyWeeks },
          },
          signal,
        }),
      ),
    enabled: productId !== null,
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 2,
  });
}
