import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap, type Schemas } from "@/lib/api/client";

export type AnalyticsRun = Schemas["AnalyticsRun"];
export type RunStep = Schemas["RunStep"];
export type RunModule = Schemas["RunModuleEnum"];
export type RunStatus = Schemas["RunStatusEnum"];
export type Classification = Schemas["Classification"];
export type ClassificationMatrix = Schemas["ClassificationMatrix"];
export type MatrixCell = Schemas["MatrixCell"];
export type Pareto = Schemas["Pareto"];

/** Modules an administrateur can launch: the whole chain or one step. */
export const LAUNCHABLE_MODULES = [
  "ALL",
  "ABC_XYZ",
  "FORECAST",
  "REPLENISHMENT",
  "ANOMALIES",
] as const satisfies readonly RunModule[];
export type LaunchableModule = (typeof LAUNCHABLE_MODULES)[number];

export const RUN_MODULES: Record<RunModule, string> = {
  ABC_XYZ: "Classification ABC/XYZ",
  FORECAST: "Prévisions",
  REPLENISHMENT: "Réapprovisionnement",
  ANOMALIES: "Détection d'anomalies",
  ALL: "Toutes les analyses",
};

export const RUN_STATUSES: Record<RunStatus, string> = {
  QUEUED: "En attente",
  RUNNING: "En cours",
  SUCCESS: "Terminée",
  FAILED: "Échouée",
};

/** A run is polled while it is queued or running. */
export const POLL_MS = 2000;

export function isActive(run: { status: RunStatus } | undefined | null): boolean {
  return run?.status === "QUEUED" || run?.status === "RUNNING";
}

export type RunFilters = {
  module?: string[];
  status?: string[];
  scheduled?: boolean;
  ordering?: string;
  page: number;
  page_size: number;
};

export type ClassificationFilters = {
  run?: number;
  search?: string;
  abc_class?: string[];
  xyz_class?: string[];
  cell?: string[];
  demand_profile?: string[];
  changed?: boolean;
  needs_attention?: boolean;
  product?: number[];
  all_runs?: boolean;
  ordering?: string;
  page: number;
  page_size: number;
};

export const analyticsKeys = {
  all: ["analytics"] as const,
  runs: () => [...analyticsKeys.all, "runs"] as const,
  runList: (filters: RunFilters) => [...analyticsKeys.runs(), "list", filters] as const,
  run: (id: number) => [...analyticsKeys.runs(), "detail", id] as const,
  classifications: () => [...analyticsKeys.all, "classifications"] as const,
  classificationList: (filters: ClassificationFilters) =>
    [...analyticsKeys.classifications(), "list", filters] as const,
  matrix: () => [...analyticsKeys.classifications(), "matrix"] as const,
  pareto: () => [...analyticsKeys.classifications(), "pareto"] as const,
};

export function useRuns(filters: RunFilters) {
  return useQuery({
    queryKey: analyticsKeys.runList(filters),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/analytics/runs/", {
          params: { query: filters },
          signal,
        }),
      ),
    placeholderData: keepPreviousData,
    // The history follows a run while one is queued or running.
    refetchInterval: (query) =>
      query.state.data?.results.some((run) => isActive(run)) ? POLL_MS : false,
  });
}

export function useRun(id: number | null) {
  return useQuery({
    queryKey: analyticsKeys.run(id ?? 0),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/analytics/runs/{id}/", {
          params: { path: { id: id ?? 0 } },
          signal,
        }),
      ),
    enabled: id !== null,
    refetchInterval: (query) => (isActive(query.state.data) ? POLL_MS : false),
  });
}

export function useTriggerRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (module: LaunchableModule) =>
      unwrap(await api.POST("/api/v1/analytics/runs/", { body: { module } })),
    onSuccess: (run) => {
      queryClient.setQueryData(analyticsKeys.run(run.id), run);
      void queryClient.invalidateQueries({ queryKey: analyticsKeys.runs() });
    },
  });
}

/** Everything a finished run changes: classes, products, dashboard, alerts, reports. */
export function invalidateAnalyticsResults(queryClient: ReturnType<typeof useQueryClient>) {
  for (const key of [
    analyticsKeys.all,
    ["catalog"],
    ["dashboard"],
    ["alerts"],
    ["notifications"],
  ]) {
    void queryClient.invalidateQueries({ queryKey: key });
  }
}

export function useClassifications(filters: ClassificationFilters, enabled = true) {
  return useQuery({
    queryKey: analyticsKeys.classificationList(filters),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/analytics/classifications/", {
          params: { query: filters },
          signal,
        }),
      ),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useClassificationMatrix() {
  return useQuery({
    queryKey: analyticsKeys.matrix(),
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/v1/analytics/classifications/matrix/", { signal })),
  });
}

export function usePareto() {
  return useQuery({
    queryKey: analyticsKeys.pareto(),
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/v1/analytics/classifications/pareto/", { signal })),
  });
}
