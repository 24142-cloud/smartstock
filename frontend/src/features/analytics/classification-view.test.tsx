import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { API, page } from "@/features/catalog/test-data";
import { SessionProvider, type SessionUser } from "@/lib/auth/session";
import { navigation, router } from "@/test/next-navigation";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { ClassificationView } from "./classification-view";
import { CLASSIFICATION, EMPTY_MATRIX, MATRIX, PARETO } from "./test-data";

vi.mock("next/navigation", () => import("@/test/next-navigation"));
// Chart.js needs a real canvas: the chart is replaced by its text alternative.
vi.mock("@/components/charts/pareto-chart", () => ({
  ParetoChart: ({ summary }: { summary: string }) => <figure role="img" aria-label={summary} />,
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
  navigation.pathname = "/classification";
  navigation.search = new URLSearchParams();
  router.replace.mockReset();
  server.use(
    http.get(`${API}/analytics/classifications/matrix`, () => HttpResponse.json(MATRIX)),
    http.get(`${API}/analytics/classifications/pareto`, () => HttpResponse.json(PARETO)),
    http.get(`${API}/analytics/classifications`, ({ request }) => {
      requests.push(new URL(request.url));
      return HttpResponse.json(page([CLASSIFICATION]));
    }),
  );
});

function renderView() {
  return renderWithProviders(
    <SessionProvider user={MANAGER}>
      <ClassificationView />
    </SessionProvider>,
  );
}

describe("ClassificationView", () => {
  it("shows the nine cells with their count and share, and the run date", async () => {
    renderView();

    const matrix = await screen.findByRole("group", { name: "Matrice ABC/XYZ" });
    expect(within(matrix).getAllByRole("button")).toHaveLength(9);
    const ax = within(matrix).getByRole("button", { name: /^Classe AX/ });
    expect(ax).toHaveTextContent("2");
    expect(ax).toHaveTextContent("80 % de la valeur");
    // AY, AZ and BZ are flagged even when empty.
    expect(within(matrix).getAllByText("À surveiller")).toHaveLength(3);
    expect(screen.getByRole("link", { name: /Mis à jour le 25\/12\/2026/ })).toHaveAttribute(
      "href",
      "/analyses?execution=7",
    );
    // In the reading panel and as the Pareto caption.
    expect(screen.getAllByText(/Classe A : 2 produits \(40,0 %\)/)).toHaveLength(2);
  });

  it("filters the table and shows the advice when a cell is clicked", async () => {
    const user = userEvent.setup();
    renderView();

    const cell = await screen.findByRole("button", { name: /^Classe BY/ });
    await user.click(cell);

    expect(router.replace).toHaveBeenCalled();
    const url = String(router.replace.mock.lastCall?.[0]);
    expect(url).toContain("cellule=BY");
  });

  it("reads the selected cell from the URL and sends it to the API", async () => {
    navigation.search = new URLSearchParams("cellule=BY");
    renderView();

    expect(await screen.findByRole("heading", { name: /Cellule/ })).toBeInTheDocument();
    expect(
      screen.getByText("Point de commande révisé chaque mois, stock de sécurité modéré."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Classe BY/ })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await waitFor(() =>
      expect(requests.some((url) => url.searchParams.get("cell") === "BY")).toBe(true),
    );
    const table = await screen.findByRole("table", { name: "Produits classés" });
    expect(await within(table).findByText("Dattes Deglet Nour, carton de 5 kg")).toBeVisible();
    expect(within(table).getByText("0,72")).toBeInTheDocument();
  });

  it("lists the recent class changes", async () => {
    renderView();

    await waitFor(() =>
      expect(requests.some((url) => url.searchParams.get("changed") === "true")).toBe(true),
    );
    const changes = (await screen.findByRole("heading", { name: "Changements de classe" })).closest(
      "[data-slot=card]",
    ) as HTMLElement;
    expect(await within(changes).findByText("Dattes Deglet Nour, carton de 5 kg")).toBeVisible();
    expect(within(changes).getByText("AY")).toBeInTheDocument();
    expect(within(changes).getByText("BY")).toBeInTheDocument();
  });

  it("explains how to get a first classification", async () => {
    server.use(
      http.get(`${API}/analytics/classifications/matrix`, () => HttpResponse.json(EMPTY_MATRIX)),
    );
    renderView();

    expect(
      await screen.findByText("La classification n'a pas encore été calculée"),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Voir les analyses" })).toHaveAttribute(
      "href",
      "/analyses",
    );
  });
});
