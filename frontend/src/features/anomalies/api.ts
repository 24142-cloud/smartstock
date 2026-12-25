import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { notificationKeys } from "@/features/alerts/api";
import { analyticsKeys } from "@/features/analytics/api";
import { dashboardKeys } from "@/features/dashboard/api";
import { ApiError, api, unwrap, type Schemas } from "@/lib/api/client";

export type Anomaly = Schemas["Anomaly"];
export type AnomalyDetail = Schemas["AnomalyDetail"];
export type AnomalyKind = Schemas["AnomalyKindEnum"];
export type AnomalyStatus = Schemas["AnomalyStatusEnum"];
export type ReviewStatus = Schemas["ReviewStatusEnum"];
export type ContributingFactor = Schemas["ContributingFactor"];
export type ReviewBody = Schemas["ReviewRequest"];

export type AnomalyFilters = {
  search?: string;
  status?: string[];
  risk_level?: string[];
  kind?: string[];
  product?: number[];
  user?: number[];
  date_from?: string;
  date_to?: string;
  ordering?: string;
  page: number;
  page_size: number;
};

export const anomalyKeys = {
  all: () => [...analyticsKeys.all, "anomalies"] as const,
  list: (filters: AnomalyFilters) => [...anomalyKeys.all(), "list", filters] as const,
  detail: (id: number) => [...anomalyKeys.all(), "detail", id] as const,
};

const noRetryOn404 = (count: number, error: unknown) =>
  !(error instanceof ApiError && error.status === 404) && count < 1;

export function useAnomalies(filters: AnomalyFilters, enabled = true) {
  return useQuery({
    queryKey: anomalyKeys.list(filters),
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/v1/analytics/anomalies/", { params: { query: filters }, signal })),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useAnomaly(id: number | null) {
  return useQuery({
    queryKey: anomalyKeys.detail(id ?? 0),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/analytics/anomalies/{id}/", {
          params: { path: { id: id ?? 0 } },
          signal,
        }),
      ),
    enabled: id !== null,
    retry: noRetryOn404,
  });
}

/** A verdict changes the lists, the bell (new high-risk count) and the dashboard. */
export function useReviewAnomaly() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ id, body }: { id: number; body: ReviewBody }) =>
      unwrap(
        await api.POST("/api/v1/analytics/anomalies/{id}/review/", {
          params: { path: { id } },
          body,
        }),
      ),
    onSuccess: () =>
      Promise.all(
        [anomalyKeys.all(), notificationKeys.all, dashboardKeys.all].map((queryKey) =>
          client.invalidateQueries({ queryKey }),
        ),
      ),
  });
}
