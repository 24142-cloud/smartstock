import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { API, page, PRODUCT } from "@/features/catalog/test-data";
import { navigation } from "@/test/next-navigation";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { MovementSheetProvider } from "./movement-sheet";
import { MovementsView } from "./movements-view";
import { MOVEMENT_IN, MOVEMENT_OUT } from "./test-data";

vi.mock("next/navigation", () => import("@/test/next-navigation"));

let requests: URL[] = [];

function serve(movements = [MOVEMENT_OUT, MOVEMENT_IN]) {
  server.use(
    http.get(`${API}/movements`, ({ request }) => {
      requests.push(new URL(request.url));
      return HttpResponse.json(page(movements));
    }),
    http.get(`${API}/movements/authors`, () =>
      HttpResponse.json([{ id: 2, full_name: "Ahmed Vall" }]),
    ),
    http.get(`${API}/products`, () => HttpResponse.json(page([PRODUCT]))),
  );
}

function renderView() {
  return renderWithProviders(
    <MovementSheetProvider>
      <MovementsView />
    </MovementSheetProvider>,
  );
}

beforeEach(() => {
  requests = [];
  navigation.pathname = "/mouvements";
  navigation.search = new URLSearchParams();
});

describe("MovementsView", () => {
  it("lists the movements with their signed quantity, reason and author", async () => {
    serve();
    renderView();

    const table = await screen.findByRole("table", { name: "Mouvements de stock" });
    await within(table).findAllByText(PRODUCT.name);
    const rows = within(table).getAllByRole("row");
    expect(rows[1]).toHaveTextContent("Sortie");
    expect(rows[1]).toHaveTextContent("Vente");
    expect(rows[1]).toHaveTextContent("−8");
    expect(rows[1]).toHaveTextContent("Ahmed Vall");
    expect(rows[2]).toHaveTextContent("+40");
    expect(rows[2]).toHaveTextContent("saisi le 22/12/2026");
    expect(screen.getByText("2 mouvements.")).toBeInTheDocument();
  });

  it("sends the URL filters to the API", async () => {
    navigation.search = new URLSearchParams(
      "type=OUT&motif=LOSS&produit=12&utilisateur=2&du=2026-12-01&au=2026-12-15&q=riz",
    );
    serve();
    renderView();

    await waitFor(() => expect(requests.length).toBeGreaterThan(0));
    const query = requests.at(-1)?.searchParams;
    expect(query?.get("movement_type")).toBe("OUT");
    expect(query?.get("reason")).toBe("LOSS");
    expect(query?.get("product")).toBe("12");
    expect(query?.get("created_by")).toBe("2");
    expect(query?.get("date_from")).toBe("2026-12-01");
    expect(query?.get("date_to")).toBe("2026-12-15");
    expect(query?.get("search")).toBe("riz");
    expect(await screen.findByText("Du 01/12/2026 au 15/12/2026")).toBeInTheDocument();
  });

  it("invites to record an entry when there is no movement yet", async () => {
    serve([]);
    renderView();

    expect(await screen.findByText("Aucun mouvement pour l'instant")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Enregistrer une entrée" })).toBeInTheDocument();
  });
});
