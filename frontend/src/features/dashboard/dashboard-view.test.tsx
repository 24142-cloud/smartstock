import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { API } from "@/features/catalog/test-data";
import { MovementSheetProvider } from "@/features/movements/movement-sheet";
import { SessionProvider, type SessionUser } from "@/lib/auth/session";
import { navigation, router } from "@/test/next-navigation";
import { CLASSIFICATION } from "@/features/analytics/test-data";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import type { DashboardSummary, MovementsChartData, TopProduct } from "./api";
import { ANOMALY } from "@/features/anomalies/test-data";

import { DashboardView } from "./dashboard-view";

const WATCHED = {
  ...CLASSIFICATION,
  id: 32,
  product: {
    ...CLASSIFICATION.product,
    id: 5,
    reference: "ELE-003",
    name: "Climatiseur split 12 000 BTU",
  },
  abc_class: "A" as const,
  xyz_class: "Z" as const,
  cell: "AZ",
  previous_abc_class: "A" as const,
  previous_xyz_class: "Z" as const,
  previous_cell: "AZ",
  class_changed: false,
  needs_attention: true,
};

vi.mock("next/navigation", () => import("@/test/next-navigation"));
// Chart.js needs a real canvas: the chart is replaced by its text alternative.
// Testing Library reads no-break spaces as plain spaces.
vi.mock("@/components/charts/movements-chart", () => ({
  MovementsChart: ({ summary, labels }: { summary: string; labels: string[] }) => (
    <figure role="img" aria-label={summary} data-labels={labels.join(",")} />
  ),
}));

const USER = {
  id: 1,
  email: "admin@smartstock.mr",
  first_name: "Mariem",
  last_name: "Sidi",
  full_name: "Mariem Sidi",
  phone: "",
  role: "ADMIN",
} as SessionUser;

const SUMMARY: DashboardSummary = {
  generated_at: "2026-12-24T14:05:00Z",
  kpis: {
    active_products: 63,
    products_added_this_month: 3,
    categories: 8,
    categories_with_open_alerts: 0,
    suppliers: 10,
    open_orders: 8,
    late_orders: 2,
    stock_value: "2553450.00",
    stock_value_30_days_ago: "3054595.00",
    out_of_stock: 2,
    out_of_stock_on_order: 2,
    low_stock: 16,
    low_stock_on_order: 12,
  },
  to_process: {
    open_alerts: {
      count: 1,
      items: [
        {
          id: 5,
          product: {
            id: 12,
            reference: "ALI-012",
            name: "Dattes Deglet Nour",
            quantity: 0,
            min_threshold: 26,
            stock_status: "out",
          },
          type: "OUT_OF_STOCK",
          type_display: "Rupture de stock",
          message: "Rupture",
          context: {},
          created_at: "2026-12-24T09:00:00Z",
          resolved_at: null,
          resolved_by: null,
          open_recommendation_id: null,
        },
      ],
    },
    due_orders: { count: 0, items: [] },
    watch_products: { count: 0, run_id: null, items: [] },
    stockout_risks: { count: 0, run_id: null, items: [] },
    recommendations: { count: 0, run_id: null, items: [] },
    high_risk_anomalies: { count: 0, run_id: null, items: [] },
  },
  forecast_summary: null,
  recent_movements: [],
};

const FORECAST_SUMMARY: NonNullable<DashboardSummary["forecast_summary"]> = {
  run_id: 9,
  finished_at: "2026-12-24T02:04:00Z",
  weeks: 4,
  period_start: "2026-12-28",
  period_end: "2027-01-24",
  expected_qty: "8120.00",
  expected_value: "3312181.90",
  last_weeks_qty: 8650,
  last_weeks_value: "3523600.00",
  change_pct: "-0.0600",
  accuracy: "0.7624",
  naive_accuracy: "0.6324",
  stockout_risk_count: 1,
  explanation: "Demande attendue sur les 4 prochaines semaines : 3 312 181,90 MRU.",
};

const RISK = {
  product: { id: 17, reference: "ALI-017", name: "Café moulu 250 g" },
  quantity: 30,
  stockout_date: "2026-12-29",
  days_left: 5,
  next_delivery_date: "2027-01-07",
  delivery_source: "ORDER" as const,
  order_id: 41,
  order_number: "CMD-2026-0041",
  expected_demand: "52.00",
  explanation: "Le stock de Café moulu 250 g devrait s'épuiser vers le 29/12.",
};

function chart(period: string): MovementsChartData {
  const monthly = period === "12m";
  return {
    period: period as MovementsChartData["period"],
    granularity: monthly ? "month" : "day",
    points: [
      {
        date: monthly ? "2026-11-01" : "2026-12-23",
        in_qty: 40,
        out_qty: 30,
        in_value: "4000.00",
        out_value: "3000.00",
      },
      {
        date: monthly ? "2026-12-01" : "2026-12-24",
        in_qty: 0,
        out_qty: 25,
        in_value: "0.00",
        out_value: "2500.00",
      },
    ],
    totals: { in_qty: 40, out_qty: 1255, in_value: "4000.00", out_value: "5500.00" },
    previous_totals: monthly
      ? null
      : { in_qty: 10, out_qty: 1000, in_value: "1000.00", out_value: "5000.00" },
  };
}

const TOP: TopProduct[] = [
  {
    product: {
      id: 3,
      reference: "BOI-001",
      name: "Eau minérale 1,5 L",
      quantity: 400,
      min_threshold: 120,
      stock_status: "ok",
    },
    demand_qty: 545,
    demand_value: "65400.00",
    trend: [10, 30, 25],
  },
];

let chartPeriods: string[] = [];

beforeEach(() => {
  chartPeriods = [];
  navigation.pathname = "/tableau-de-bord";
  navigation.search = new URLSearchParams();
  router.replace.mockClear();
  server.use(
    http.get(`${API}/dashboard/summary`, () => HttpResponse.json(SUMMARY)),
    http.get(`${API}/dashboard/movements-chart`, ({ request }) => {
      const period = new URL(request.url).searchParams.get("period") ?? "30d";
      chartPeriods.push(period);
      return HttpResponse.json(chart(period));
    }),
    http.get(`${API}/dashboard/top-products`, () => HttpResponse.json(TOP)),
  );
});

function renderView() {
  return renderWithProviders(
    <SessionProvider user={USER}>
      <MovementSheetProvider>
        <DashboardView />
      </MovementSheetProvider>
    </SessionProvider>,
  );
}

describe("DashboardView", () => {
  it("greets the user and states when the figures were computed", async () => {
    renderView();

    expect(screen.getByRole("heading", { level: 1, name: "Bonjour Mariem" })).toBeInTheDocument();
    expect(await screen.findByText("Situation au 24/12/2026 à 14:05")).toBeInTheDocument();
    expect(await screen.findByText("Sorties sur les 30 derniers jours")).toBeInTheDocument();
    expect(screen.getByText("dont 2 en retard")).toBeInTheDocument();
  });

  it("gives each KPI its secondary line and its filtered list", async () => {
    renderView();
    const tiles = await screen.findByRole("region", { name: "Indicateurs" });
    const tile = (label: RegExp) => within(tiles).getByRole("link", { name: label });

    expect(await within(tiles).findByText("+3 ce mois")).toBeInTheDocument();
    expect(tile(/^Catégories/)).toHaveTextContent("Aucune alerte ouverte");
    expect(tile(/^Fournisseurs/)).toHaveTextContent("8 commandes en cours, dont 2 en retard");
    expect(tile(/^Valeur du stock/)).toHaveTextContent("2,6 M MRU");
    expect(tile(/^Valeur du stock/)).toHaveTextContent("−16 % sur 30 jours");
    expect(tile(/^Valeur du stock/)).toHaveAttribute("href", "/produits?tri=-stock_value");
    expect(tile(/^En rupture/)).toHaveTextContent("sur 63 produits, tous déjà en commande");
    expect(tile(/^En rupture/)).toHaveAttribute("href", "/produits?etat=out");
    expect(tile(/^Stock faible/)).toHaveTextContent("12 déjà en commande");
    expect(tile(/^Stock faible/)).toHaveAttribute("href", "/produits?etat=low");
  });

  it("compares the exits with the period before, when the history covers it", async () => {
    renderView();

    expect(
      await screen.findByText(/Sorties \+26 % par rapport à la période précédente\./),
    ).toBeInTheDocument();
    expect(screen.getByRole("img")).toHaveAttribute("data-labels", "23/12,24/12");
  });

  it("reads the period from the URL and writes the new one", async () => {
    navigation.search = new URLSearchParams("periode=12m");
    renderView();

    const figure = await screen.findByRole("img", { name: /par mois sur les 12 derniers mois/ });
    expect(figure).toHaveAttribute("data-labels", "nov. 26,déc. 26");
    // No comparison: the history does not cover the 12 months before.
    expect(screen.queryByText(/par rapport à la période précédente/)).toBeNull();
    expect(chartPeriods).toContain("12m");

    screen.getByRole("radio", { name: "7 j" }).click();
    expect(router.replace).toHaveBeenCalledWith("/tableau-de-bord?periode=7j", { scroll: false });
    screen.getByRole("radio", { name: "30 j" }).click();
    expect(router.replace).toHaveBeenLastCalledWith("/tableau-de-bord", { scroll: false });
  });

  it("lists what to process and the most requested products", async () => {
    renderView();

    const alerts = await screen.findByRole("region", { name: "Alertes ouvertes" });
    expect(await within(alerts).findByRole("link", { name: "Dattes Deglet Nour" })).toHaveAttribute(
      "href",
      "/produits/12",
    );
    expect(within(alerts).getByText("Rupture")).toBeInTheDocument();
    expect(
      screen.getByText("Aucune livraison attendue aujourd'hui ni en retard."),
    ).toBeInTheDocument();
    expect(await screen.findAllByRole("link", { name: "Eau minérale 1,5 L" })).toHaveLength(2);
    expect(screen.getAllByText("545 unités")).toHaveLength(2);
    expect(screen.getByText("Aucun mouvement enregistré")).toBeInTheDocument();
  });

  it("lists the new high-risk anomalies, each linked to its page", async () => {
    server.use(
      http.get(`${API}/dashboard/summary`, () =>
        HttpResponse.json({
          ...SUMMARY,
          to_process: {
            ...SUMMARY.to_process,
            high_risk_anomalies: { count: 1, run_id: 12, items: [ANOMALY] },
          },
        }),
      ),
    );
    renderView();

    const group = await screen.findByRole("region", { name: "Anomalies à risque élevé" });
    expect(await within(group).findByRole("link", { name: ANOMALY.product.name })).toHaveAttribute(
      "href",
      "/anomalies/31",
    );
    expect(within(group).getByText("Sortie anormalement élevée · 21/12/2026")).toBeInTheDocument();
    expect(within(group).getByText("Risque élevé")).toBeInTheDocument();
    expect(within(group).getByRole("link", { name: /Voir tout/ })).toHaveAttribute(
      "href",
      "/anomalies?risque=HIGH",
    );
  });

  it("says when anomaly detection has not run yet", async () => {
    renderView();
    expect(
      await screen.findByText("La détection d'anomalies n'a pas encore été lancée."),
    ).toBeInTheDocument();
  });

  it("lists the products to watch: class changes and unpredictable valuable products", async () => {
    server.use(
      http.get(`${API}/dashboard/summary`, () =>
        HttpResponse.json({
          ...SUMMARY,
          to_process: {
            ...SUMMARY.to_process,
            watch_products: { count: 2, run_id: 7, items: [CLASSIFICATION, WATCHED] },
          },
        }),
      ),
    );
    renderView();

    const watch = await screen.findByRole("region", { name: "Produits à surveiller" });
    expect(await within(watch).findByText("Passé de AY à BY")).toBeInTheDocument();
    expect(within(watch).getByRole("link", { name: WATCHED.product.name })).toHaveAttribute(
      "href",
      `/produits/${WATCHED.product.id}`,
    );
    expect(within(watch).getByText("AZ")).toBeInTheDocument();
    expect(within(watch).getByRole("link", { name: /Voir tout/ })).toHaveAttribute(
      "href",
      "/classification?surveiller=1",
    );
  });

  it("shows the forecast of the next weeks and the products at risk before delivery", async () => {
    server.use(
      http.get(`${API}/dashboard/summary`, () =>
        HttpResponse.json({
          ...SUMMARY,
          to_process: {
            ...SUMMARY.to_process,
            stockout_risks: { count: 1, run_id: 9, items: [RISK] },
          },
          forecast_summary: FORECAST_SUMMARY,
        }),
      ),
    );
    renderView();

    const section = await screen.findByRole("region", {
      name: "Prévisions — 4 prochaines semaines",
    });
    expect(await within(section).findByText("3,3 M MRU")).toBeInTheDocument();
    expect(
      within(section).getByText(/8 120 unités, −6 % par rapport aux 4 dernières/),
    ).toBeInTheDocument();
    expect(within(section).getByText("76,2 %")).toBeInTheDocument();
    expect(within(section).getByText("Référence naïve : 63,2 %.")).toBeInTheDocument();
    expect(within(section).getByRole("link", { name: "Voir les prévisions" })).toHaveAttribute(
      "href",
      "/previsions",
    );

    const risks = screen.getByRole("region", { name: "Risque de rupture avant livraison" });
    expect(within(risks).getByRole("link", { name: RISK.product.name })).toHaveAttribute(
      "href",
      "/previsions/17",
    );
    expect(within(risks).getByText("Livraison CMD-2026-0041 le 07/01/2027")).toBeInTheDocument();
    expect(within(risks).getByText("Rupture dans 5 j")).toBeInTheDocument();
  });

  it("says when no forecast has been computed yet", async () => {
    renderView();

    expect(
      await screen.findByText(/Les prévisions n'ont pas encore été calculées : elles le sont/),
    ).toBeInTheDocument();
    const risks = screen.getByRole("region", { name: "Risque de rupture avant livraison" });
    expect(
      within(risks).getByText("Les prévisions n'ont pas encore été calculées."),
    ).toBeInTheDocument();
  });

  it("exports the stock state as a PDF", async () => {
    let format: string | null = null;
    server.use(
      http.get(`${API}/reports/stock-state`, ({ request }) => {
        format = new URL(request.url).searchParams.get("format");
        return new HttpResponse(new Uint8Array([0x25, 0x50, 0x44, 0x46]), {
          headers: {
            "Content-Type": "application/pdf",
            "Content-Disposition": 'attachment; filename="etat-du-stock-2026-12-24.pdf"',
          },
        });
      }),
    );
    URL.createObjectURL = vi.fn(() => "blob:report");
    URL.revokeObjectURL = vi.fn();
    const saved: string[] = [];
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      saved.push(this.download);
    });
    renderView();

    screen.getByRole("button", { name: "Exporter l'état du stock en PDF" }).click();

    expect(await screen.findByText("PDF téléchargé")).toBeInTheDocument();
    expect(format).toBe("pdf");
    expect(saved).toEqual(["etat-du-stock-2026-12-24.pdf"]);
    click.mockRestore();
  });
});
