import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { API, page } from "@/features/catalog/test-data";
import { SessionProvider, type SessionUser } from "@/lib/auth/session";
import { navigation, router } from "@/test/next-navigation";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { ForecastsView } from "./forecasts-view";
import { forecastPoints, ProductForecastContent } from "./product-forecast";
import { EMPTY_SUMMARY, OVERVIEW_ITEM, PRODUCT_FORECAST, SUMMARY } from "./test-data";

vi.mock("next/navigation", () => import("@/test/next-navigation"));
// Chart.js needs a real canvas: the chart is replaced by its text alternative.
vi.mock("@/components/charts/forecast-chart", () => ({
  ForecastChart: ({ summary }: { summary: string }) => <figure role="img" aria-label={summary} />,
}));

const MANAGER = {
  id: 2,
  email: "gestionnaire@smartstock.mr",
  first_name: "Ahmed",
  last_name: "Vall",
  full_name: "Ahmed Vall",
  phone: "",
  role: "MANAGER",
  role_display: "Gestionnaire",
  last_login: null,
} as SessionUser;

let requests: URL[] = [];

beforeEach(() => {
  requests = [];
  navigation.pathname = "/previsions";
  navigation.search = new URLSearchParams();
  router.replace.mockReset();
  server.use(
    http.get(`${API}/analytics/forecasts/summary`, () => HttpResponse.json(SUMMARY)),
    http.get(`${API}/analytics/forecasts/overview`, ({ request }) => {
      requests.push(new URL(request.url));
      return HttpResponse.json(page([OVERVIEW_ITEM]));
    }),
    http.get(`${API}/analytics/forecasts/by-product/:id`, () =>
      HttpResponse.json(PRODUCT_FORECAST),
    ),
  );
});

function renderWithSession(children: React.ReactNode) {
  return renderWithProviders(<SessionProvider user={MANAGER}>{children}</SessionProvider>);
}

describe("ForecastsView", () => {
  it("compares the models with the naive baseline and counts the low-confidence products", async () => {
    renderWithSession(<ForecastsView />);

    expect(await screen.findByText("76,2 %")).toBeInTheDocument();
    expect(
      screen.getByText(/Référence naïve : 63,2 % · un modèle fait mieux pour 88,9 % des produits/),
    ).toBeInTheDocument();
    expect(screen.getByText("79 %")).toBeInTheDocument();
    expect(screen.getByText(/2 produits avec moins de 8 semaines/)).toBeInTheDocument();
    const wins = screen.getByRole("list", { name: "Modèles retenus le plus souvent" });
    expect(within(wins).getAllByRole("listitem")).toHaveLength(2);
    expect(within(wins).getByText("Modèle global")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Mises à jour le 25\/12\/2026/ })).toHaveAttribute(
      "href",
      "/analyses?execution=8",
    );
  });

  it("lists each product with its model, accuracy, expected demand, trend and confidence", async () => {
    renderWithSession(<ForecastsView />);

    const link = await screen.findByRole("link", { name: OVERVIEW_ITEM.product.name });
    expect(link).toHaveAttribute("href", `/previsions/${OVERVIEW_ITEM.product.id}`);
    const row = link.closest("tr");
    expect(row).not.toBeNull();
    const cells = within(row as HTMLElement);
    expect(cells.getByText("Régression ridge")).toBeInTheDocument();
    expect(cells.getByText("82 %")).toBeInTheDocument();
    expect(cells.getByText("bat la référence")).toBeInTheDocument();
    expect(cells.getByText("85 %")).toBeInTheDocument();
    expect(cells.getByText("96")).toBeInTheDocument();
    expect(cells.getByText("70 à 124")).toBeInTheDocument();
    expect(cells.getByText("En hausse")).toBeInTheDocument();
    expect(cells.getByText("Normale")).toBeInTheDocument();
  });

  it("sends the class, profile, confidence and trend filters from the URL", async () => {
    navigation.search = new URLSearchParams(
      "abc=A&profil=INTERMITTENT&confiance=faible&tendance=DOWN",
    );
    renderWithSession(<ForecastsView />);

    await screen.findByRole("link", { name: OVERVIEW_ITEM.product.name });
    await waitFor(() => {
      const params = requests.at(-1)?.searchParams;
      expect(params?.getAll("abc_class")).toEqual(["A"]);
      expect(params?.getAll("demand_profile")).toEqual(["INTERMITTENT"]);
      expect(params?.get("is_low_confidence")).toBe("true");
      expect(params?.getAll("trend")).toEqual(["DOWN"]);
    });
    expect(
      await screen.findByRole("button", { name: /Retirer le filtre Confiance faible/ }),
    ).toBeVisible();
  });

  it("does not filter the confidence when both values are selected", async () => {
    navigation.search = new URLSearchParams("confiance=faible&confiance=normale");
    renderWithSession(<ForecastsView />);

    await screen.findByRole("link", { name: OVERVIEW_ITEM.product.name });
    expect(requests.at(-1)?.searchParams.has("is_low_confidence")).toBe(false);
  });

  it("explains where the forecasts come from before the first run", async () => {
    server.use(
      http.get(`${API}/analytics/forecasts/summary`, () => HttpResponse.json(EMPTY_SUMMARY)),
    );
    renderWithSession(<ForecastsView />);

    expect(
      await screen.findByText("Les prévisions n'ont pas encore été calculées"),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Voir les analyses" })).toHaveAttribute(
      "href",
      "/analyses",
    );
    expect(requests).toHaveLength(0);
  });
});

describe("forecastPoints", () => {
  it("lays every week out, leaves the week in progress empty and marks past forecasts", () => {
    const points = forecastPoints(PRODUCT_FORECAST);

    expect(points.map((point) => point.label)).toEqual([
      "30/11",
      "07/12",
      "14/12",
      "21/12",
      "28/12",
      "04/01",
    ]);
    expect(points[2]).toMatchObject({
      actual: 22,
      predicted: 21,
      lower: 15,
      upper: 27,
      compare: true,
    });
    expect(points[3]).toMatchObject({ actual: null, predicted: null });
    expect(points[4]).toMatchObject({ actual: null, predicted: 23, lower: 17, upper: 30 });
    expect(points[0]?.compare).toBeUndefined();
  });
});

describe("ProductForecastContent", () => {
  it("shows the chosen model with its reason, metrics, candidates and the disclaimer", async () => {
    const user = userEvent.setup();
    renderWithSession(<ProductForecastContent productId={12} />);

    expect(
      await screen.findByText("Croston/SBA : demande intermittente, des semaines sans vente."),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: /prévision de 48 unités sur 2 semaines \(38 à 59/ }),
    ).toBeInTheDocument();
    expect(screen.getByText("86 %")).toBeInTheDocument();
    expect(screen.getByText("−0,40 u./sem.")).toBeInTheDocument();
    expect(screen.getByText(/Référence naïve : précision 78 %, WAPE 22 %/)).toBeInTheDocument();
    expect(screen.getByText("95 % sur 1 semaine")).toBeInTheDocument();

    const candidates = screen.getByRole("table");
    expect(within(candidates).getAllByRole("row")).toHaveLength(3);
    expect(within(candidates).getByText("Retenu")).toBeInTheDocument();

    expect(screen.getByText("Demande stable sur les 12 dernières semaines.")).toBeInTheDocument();
    expect(screen.getByText("Demande plus forte en février et mars.")).toBeInTheDocument();
    expect(screen.getByText("Estimation")).toBeInTheDocument();
    expect(screen.getByText("Estimation statistique, pas une garantie.")).toBeInTheDocument();

    await user.hover(screen.getAllByRole("button", { name: "WAPE" })[0] as HTMLElement);
    expect(await screen.findAllByText(/Erreur absolue pondérée/)).not.toHaveLength(0);
  });

  it("says when a product has no forecast yet", async () => {
    server.use(
      http.get(`${API}/analytics/forecasts/by-product/:id`, () =>
        HttpResponse.json(
          { type: "not_found", detail: "Aucune prévision pour ce produit.", errors: {} },
          { status: 404 },
        ),
      ),
    );
    renderWithSession(<ProductForecastContent productId={12} />);

    expect(await screen.findByText("Pas encore de prévision pour ce produit")).toBeInTheDocument();
  });
});
