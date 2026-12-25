import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { API, page } from "@/features/catalog/test-data";
import { MovementSheetProvider } from "@/features/movements/movement-sheet";
import { navigation } from "@/test/next-navigation";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import type { Alert } from "./api";
import { AlertsView } from "./alerts-view";

vi.mock("next/navigation", () => import("@/test/next-navigation"));

const LOW: Alert = {
  id: 77,
  product: {
    id: 12,
    reference: "EPI-00012",
    name: "Riz parfumé 5 kg",
    quantity: 42,
    min_threshold: 50,
    stock_status: "low",
  },
  type: "LOW_STOCK",
  type_display: "Stock faible",
  message: "Stock faible : 42 unités pour un seuil de 50.",
  context: { quantity: 42, min_threshold: 50 },
  created_at: "2026-12-21T16:30:00Z",
  resolved_at: null,
  resolved_by: null,
  open_recommendation_id: null,
};

let requests: URL[] = [];

beforeEach(() => {
  requests = [];
  navigation.pathname = "/alertes";
  navigation.search = new URLSearchParams();
  server.use(
    http.get(`${API}/alerts`, ({ request }) => {
      const url = new URL(request.url);
      requests.push(url);
      const resolved = url.searchParams.get("status") === "resolved";
      return HttpResponse.json(
        page([resolved ? { ...LOW, resolved_at: "2026-12-22T09:00:00Z" } : LOW]),
      );
    }),
    http.get(`${API}/notifications/summary`, () =>
      HttpResponse.json({
        open_alerts_count: 1,
        out_of_stock_count: 0,
        low_stock_count: 1,
        new_high_risk_anomalies_count: 0,
        items: [],
      }),
    ),
  );
});

function renderView() {
  return renderWithProviders(
    <MovementSheetProvider>
      <AlertsView />
    </MovementSheetProvider>,
  );
}

describe("AlertsView", () => {
  it("lists the open alerts with the product and its stock", async () => {
    renderView();

    const table = await screen.findByRole("table", { name: "Alertes ouvertes" });
    await within(table).findByText("Riz parfumé 5 kg");
    const row = within(table).getAllByRole("row")[1];
    expect(row).toHaveTextContent("Stock faible");
    expect(
      within(row as HTMLElement).getByRole("link", { name: "Riz parfumé 5 kg" }),
    ).toHaveAttribute("href", "/produits/12");
    expect(row).toHaveTextContent("seuil 50");
    expect(requests.at(-1)?.searchParams.get("status")).toBe("open");
    expect(await screen.findByRole("tab", { name: "Ouvertes (1)" })).toBeInTheDocument();
  });

  it("shows how an alert of the history was resolved", async () => {
    navigation.search = new URLSearchParams("vue=historique");
    renderView();

    const table = await screen.findByRole("table", { name: "Alertes résolues" });
    await within(table).findByText("Riz parfumé 5 kg");
    expect(table).toHaveTextContent("automatiquement, par une entrée de stock");
    await waitFor(() => expect(requests.at(-1)?.searchParams.get("status")).toBe("resolved"));
  });
});
