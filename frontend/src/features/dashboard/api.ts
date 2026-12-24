import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { api, unwrap, type Schemas } from "@/lib/api/client";

export type DashboardSummary = Schemas["DashboardSummary"];
export type MovementsChartData = Schemas["MovementsChart"];
export type TopProduct = Schemas["TopProduct"];
export type ChartPeriod = "7d" | "30d" | "90d" | "12m";

export const dashboardKeys = {
  all: ["dashboard"] as const,
  summary: () => [...dashboardKeys.all, "summary"] as const,
  chart: (period: ChartPeriod) => [...dashboardKeys.all, "chart", period] as const,
  top: (order: "most" | "least", days: number) =>
    [...dashboardKeys.all, "top", order, days] as const,
};

/** The summary stays fresh for a minute; a movement or an order invalidates it at once. */
const STALE = 60_000;

export function useDashboardSummary() {
  return useQuery({
    queryKey: dashboardKeys.summary(),
    queryFn: async ({ signal }) => unwrap(await api.GET("/api/v1/dashboard/summary/", { signal })),
    staleTime: STALE,
  });
}

export function useMovementsChart(period: ChartPeriod) {
  return useQuery({
    queryKey: dashboardKeys.chart(period),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/dashboard/movements-chart/", {
          params: { query: { period } },
          signal,
        }),
      ),
    staleTime: STALE,
    placeholderData: keepPreviousData,
  });
}

export function useTopProducts(order: "most" | "least", days: number) {
  return useQuery({
    queryKey: dashboardKeys.top(order, days),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/dashboard/top-products/", {
          params: { query: { order, days, limit: 5 } },
          signal,
        }),
      ),
    staleTime: STALE,
    placeholderData: keepPreviousData,
  });
}
