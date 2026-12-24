import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap, type Schemas } from "@/lib/api/client";

export type Alert = Schemas["Alert"];
export type AlertType = Schemas["AlertTypeEnum"];
export type NotificationSummary = Schemas["NotificationSummary"];

/** How often the bell asks for new alerts. */
export const NOTIFICATIONS_INTERVAL = 60_000;

export type AlertFilters = {
  status?: "open" | "resolved";
  type?: string[];
  product?: number[];
  search?: string;
  date_from?: string;
  date_to?: string;
  ordering?: string;
  page: number;
  page_size: number;
};

export const alertKeys = {
  all: ["alerts"] as const,
  list: (filters: AlertFilters) => [...alertKeys.all, "list", filters] as const,
};

export const notificationKeys = {
  all: ["notifications"] as const,
  summary: () => [...notificationKeys.all, "summary"] as const,
};

export function useAlerts(filters: AlertFilters) {
  return useQuery({
    queryKey: alertKeys.list(filters),
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/v1/alerts/", { params: { query: filters }, signal })),
    placeholderData: keepPreviousData,
  });
}

/** Open alerts counts and the latest items, refreshed every 60 s (also in background). */
export function useNotificationSummary() {
  return useQuery({
    queryKey: notificationKeys.summary(),
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/v1/notifications/summary/", { signal })),
    refetchInterval: NOTIFICATIONS_INTERVAL,
    staleTime: 30_000,
  });
}

/** Closes a class-change alert by hand (stock alerts close themselves). */
export function useResolveAlert() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (id: number) =>
      unwrap(await api.POST("/api/v1/alerts/{id}/resolve/", { params: { path: { id } } })),
    onSuccess: () =>
      Promise.all(
        [alertKeys.all, notificationKeys.all].map((queryKey) =>
          client.invalidateQueries({ queryKey }),
        ),
      ),
  });
}
