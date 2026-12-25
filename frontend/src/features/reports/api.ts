import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { api, ApiError, messageOf, unwrap, type Schemas } from "@/lib/api/client";

export type Report = Schemas["Report"];
export type ReportTable = Schemas["ReportTable"];
export type ReportColumn = Schemas["ReportColumn"];
export type ReportTotal = Schemas["ReportTotal"];
export type ReportValueKind = Schemas["ReportValueKindEnum"];

export type ReportKind = "stock-state" | "product-performance" | "movements";
export type FileFormat = "pdf" | "xlsx";

/** The filters of a report, as the API reads them (several values comma separated). */
export type ReportQuery = {
  category?: string;
  supplier?: string;
  stock_status?: string;
  abc_class?: string;
  date_from?: string;
  date_to?: string;
  movement_type?: string;
  reason?: string;
  product?: string;
  created_by?: string;
};

/** `["1", "4"]` → `"1,4"`; nothing selected → no parameter. */
export function joined(values: string[]): string | undefined {
  return values.length > 0 ? values.join(",") : undefined;
}

export const reportKeys = {
  all: ["reports"] as const,
  preview: (kind: ReportKind, query: ReportQuery) =>
    [...reportKeys.all, "preview", kind, query] as const,
};

type Format = "json" | FileFormat;

/** One typed call per report: the three endpoints share their shape. */
function request(kind: ReportKind, query: ReportQuery, format: Format, signal?: AbortSignal) {
  const parseAs = format === "json" ? "json" : "blob";
  switch (kind) {
    case "stock-state":
      return api.GET("/api/v1/reports/stock-state/", {
        params: {
          query: {
            category: query.category,
            supplier: query.supplier,
            stock_status: query.stock_status,
            format,
          },
        },
        parseAs,
        signal,
      });
    case "product-performance":
      return api.GET("/api/v1/reports/product-performance/", {
        params: {
          query: {
            category: query.category,
            supplier: query.supplier,
            abc_class: query.abc_class,
            date_from: query.date_from,
            date_to: query.date_to,
            format,
          },
        },
        parseAs,
        signal,
      });
    case "movements":
      return api.GET("/api/v1/reports/movements/", {
        params: {
          query: {
            date_from: query.date_from ?? "",
            date_to: query.date_to ?? "",
            movement_type: query.movement_type,
            reason: query.reason,
            product: query.product,
            category: query.category,
            created_by: query.created_by,
            format,
          },
        },
        parseAs,
        signal,
      });
  }
}

/** The JSON preview: the same table as the file (its first 200 rows). */
export function useReportPreview(kind: ReportKind, query: ReportQuery, enabled: boolean) {
  return useQuery({
    queryKey: reportKeys.preview(kind, query),
    queryFn: async ({ signal }) =>
      unwrap(await request(kind, query, "json", signal)) as unknown as Report,
    enabled,
    placeholderData: keepPreviousData,
    staleTime: 30_000,
  });
}

/** `attachment; filename="etat-du-stock-2026-12-24.pdf"` → the file name. */
export function filenameOf(disposition: string | null, fallback: string): string {
  const match = disposition?.match(/filename="?([^";]+)"?/);
  return match?.[1] ?? fallback;
}

/**
 * Downloads a report file through the BFF proxy (binary body relayed as is), then saves
 * it under the name the API gives. Throws an `ApiError` with the API's French message.
 */
export async function downloadReport(
  kind: ReportKind,
  query: ReportQuery,
  format: FileFormat,
): Promise<string> {
  const result = await request(kind, query, format);
  const blob = unwrap(result) as unknown as Blob;
  const filename = filenameOf(
    result.response.headers.get("Content-Disposition"),
    `${kind}.${format}`,
  );
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
  return filename;
}

/** The first field message of a refused request (« La période ne peut pas dépasser 3 ans. »). */
export function problemOf(error: unknown): string {
  if (error instanceof ApiError) {
    for (const messages of Object.values(error.errors)) {
      if (Array.isArray(messages) && typeof messages[0] === "string") return messages[0];
    }
  }
  return messageOf(error);
}
