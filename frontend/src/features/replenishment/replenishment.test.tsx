import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { API, page, SUPPLIER } from "@/features/catalog/test-data";
import { ORDER } from "@/features/orders/test-data";
import { SessionProvider, type SessionUser } from "@/lib/auth/session";
import { navigation, router } from "@/test/next-navigation";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { CoverBar } from "./labels";
import { ReplenishmentView } from "./replenishment-view";
import { EMPTY_SUMMARY, OIL, RICE, SUMMARY, TEA } from "./test-data";

vi.mock("next/navigation", () => import("@/test/next-navigation"));
// Chart.js needs a real canvas: the chart is replaced by its text alternative.
vi.mock("@/components/charts/simulation-chart", () => ({
  SimulationChart: ({ summary }: { summary: string }) => <figure role="img" aria-label={summary} />,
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

let created: unknown[] = [];
let dismissed: { id: string; body: unknown }[] = [];
let listed: URL[] = [];

beforeEach(() => {
  created = [];
  dismissed = [];
  listed = [];
  navigation.pathname = "/reapprovisionnement";
  navigation.search = new URLSearchParams();
  router.replace.mockReset();
  server.use(
    http.get(`${API}/analytics/recommendations/summary`, () => HttpResponse.json(SUMMARY)),
    http.get(`${API}/analytics/recommendations`, ({ request }) => {
      listed.push(new URL(request.url));
      return HttpResponse.json(page([RICE, OIL, TEA]));
    }),
    http.get(`${API}/analytics/recommendations/:id`, ({ params }) =>
      HttpResponse.json([RICE, OIL, TEA].find((rec) => String(rec.id) === params.id)),
    ),
    http.get(`${API}/suppliers`, () =>
      HttpResponse.json(
        page([
          { ...SUPPLIER, id: 1, name: "Comptoir Atlantique Import" },
          { ...SUPPLIER, id: 2, name: "Société Mauritanienne de Distribution" },
        ]),
      ),
    ),
    http.post(`${API}/analytics/recommendations/create-orders`, async ({ request }) => {
      created.push(await request.json());
      return HttpResponse.json(
        {
          orders: [
            { ...ORDER, id: 51, number: "CMD-2026-0051" },
            { ...ORDER, id: 52, number: "CMD-2026-0052" },
          ],
        },
        { status: 201 },
      );
    }),
    http.post(`${API}/analytics/recommendations/:id/dismiss`, async ({ params, request }) => {
      dismissed.push({ id: String(params.id), body: await request.json() });
      return HttpResponse.json({ ...RICE, status: "DISMISSED" });
    }),
  );
});

function renderView() {
  return renderWithProviders(
    <SessionProvider user={MANAGER}>
      <ReplenishmentView />
    </SessionProvider>,
  );
}

async function rowOf(name: string) {
  const button = await screen.findByRole("button", { name });
  const row = button.closest("tr");
  expect(row).not.toBeNull();
  return row as HTMLElement;
}

describe("ReplenishmentView", () => {
  it("sums up what to order, the priorities and the simulation", async () => {
    renderView();

    expect(await screen.findByText("Commandes à passer")).toBeInTheDocument();
    expect(screen.getByText(/475 000,00 MRU pour les commandes à passer/)).toBeVisible();
    expect(screen.getByText("Jours de rupture simulés (6 mois)")).toBeInTheDocument();
    expect(screen.getByText(/Contre 21 avec les seuils actuels/)).toBeInTheDocument();
    const priorities = screen.getByRole("list", { name: "Recommandations par priorité" });
    expect(within(priorities).getAllByRole("button")).toHaveLength(3);
    expect(screen.getByText(/Aucun budget d'achat/)).toBeInTheDocument();
  });

  it("shows each recommendation with its priority, cover, quantity, date and cost", async () => {
    renderView();

    const row = within(await rowOf(RICE.product.name));
    expect(row.getByText("Haute")).toBeInTheDocument();
    expect(
      row.getByRole("img", { name: /Couverture 2,0\sj pour un délai de 7,0\sj/ }),
    ).toBeInTheDocument();
    expect(row.getByText("300")).toBeInTheDocument();
    expect(row.getByText("375 000,00 MRU")).toBeInTheDocument();
    // TEA is for later: its date is shown instead of « Aujourd'hui ».
    expect(within(await rowOf(TEA.product.name)).getByText("10/01/2027")).toBeInTheDocument();
  });

  it("sends the priority, supplier and due filters from the URL", async () => {
    navigation.search = new URLSearchParams("priorite=HIGH&fournisseur=2&echeance=maintenant");
    renderView();

    await rowOf(RICE.product.name);
    await waitFor(() => {
      const params = listed.at(-1)?.searchParams;
      expect(params?.getAll("priority")).toEqual(["HIGH"]);
      expect(params?.getAll("supplier")).toEqual(["2"]);
      expect(params?.get("due_before")).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    });
  });

  it("reviews the selection by supplier and creates one order per supplier", async () => {
    const user = userEvent.setup();
    renderView();

    const create = await screen.findByRole("button", { name: /Créer les commandes/ });
    expect(create).toBeDisabled();
    for (const rec of [RICE, OIL, TEA]) {
      await user.click(
        await screen.findByRole("checkbox", { name: `Sélectionner ${rec.product.name}` }),
      );
    }
    expect(screen.getByText(/3 recommandations sélectionnées · 2 fournisseurs/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Créer les commandes (3)" }));

    const dialog = await screen.findByRole("dialog", { name: "Créer 2 commandes" });
    const atlantique = within(dialog).getByRole("region", {
      name: "Commande Comptoir Atlantique Import",
    });
    expect(within(atlantique).getByText("2 lignes")).toBeInTheDocument();
    expect(within(atlantique).getByText("475 000,00 MRU")).toBeInTheDocument();

    const quantity = within(dialog).getByLabelText(`Quantité de ${TEA.product.name}`);
    await user.clear(quantity);
    await user.type(quantity, "60");
    expect(
      within(
        within(dialog).getByRole("region", {
          name: "Commande Société Mauritanienne de Distribution",
        }),
      ).getAllByText("24 600,00 MRU"),
    ).toHaveLength(2);

    await user.click(within(dialog).getByRole("button", { name: "Créer les 2 commandes" }));
    await waitFor(() =>
      expect(created).toEqual([
        {
          items: [
            { recommendation: 11, quantity: 300, unit_cost: "1250.00" },
            { recommendation: 12, quantity: 80, unit_cost: "1250.00" },
            { recommendation: 13, quantity: 60, unit_cost: "410.00" },
          ],
        },
      ]),
    );
    expect(await screen.findByText("2 commandes créées")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "CMD-2026-0051" })).toHaveAttribute(
      "href",
      "/commandes/51",
    );
  });

  it("blocks an invalid line and keeps the dialog open on a 409", async () => {
    server.use(
      http.post(`${API}/analytics/recommendations/create-orders`, () =>
        HttpResponse.json(
          {
            detail:
              "La recommandation pour PRD-00101 a déjà été traitée ou n'est plus à jour. Aucune commande créée.",
          },
          { status: 409 },
        ),
      ),
    );
    const user = userEvent.setup();
    renderView();

    const row = within(await rowOf(RICE.product.name));
    await user.click(row.getByRole("button", { name: `Actions pour ${RICE.product.name}` }));
    await user.click(await screen.findByRole("menuitem", { name: "Créer la commande" }));
    const dialog = await screen.findByRole("dialog", {
      name: "Créer la commande chez Comptoir Atlantique Import",
    });
    const cost = within(dialog).getByLabelText(`Coût unitaire de ${RICE.product.name}`);
    await user.clear(cost);
    await user.type(cost, "abc");
    await user.click(within(dialog).getByRole("button", { name: "Créer la commande" }));
    expect(within(dialog).getByText(/Saisissez un montant/)).toBeVisible();
    expect(created).toEqual([]);

    await user.clear(cost);
    await user.type(cost, "1200,50");
    await user.click(within(dialog).getByRole("button", { name: "Créer la commande" }));
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      "a déjà été traitée ou n'est plus à jour",
    );
  });

  it("asks for a reason before dismissing", async () => {
    const user = userEvent.setup();
    renderView();

    const row = within(await rowOf(OIL.product.name));
    await user.click(row.getByRole("button", { name: `Actions pour ${OIL.product.name}` }));
    await user.click(await screen.findByRole("menuitem", { name: "Ignorer" }));
    const dialog = await screen.findByRole("alertdialog", { name: "Ignorer la recommandation" });
    await user.click(within(dialog).getByRole("button", { name: "Ignorer la recommandation" }));
    expect(
      within(dialog).getByText("Indiquez pourquoi cette recommandation est ignorée."),
    ).toBeVisible();

    await user.type(within(dialog).getByLabelText("Motif"), "Produit en fin de série");
    await user.click(within(dialog).getByRole("button", { name: "Ignorer la recommandation" }));
    await waitFor(() =>
      expect(dismissed).toEqual([{ id: "12", body: { reason: "Produit en fin de série" } }]),
    );
    expect(await screen.findByText("Recommandation ignorée")).toBeInTheDocument();
  });

  it("opens the side sheet with the rationale, the values and the simulation", async () => {
    navigation.search = new URLSearchParams(`recommandation=${RICE.id}`);
    renderView();

    const sheet = await screen.findByRole("dialog", { name: RICE.product.name });
    expect(await within(sheet).findByText(RICE.rationale)).toBeInTheDocument();
    expect(within(sheet).getByText("Stock de sécurité")).toBeInTheDocument();
    expect(within(sheet).getByText("24 unités")).toBeInTheDocument();
    expect(within(sheet).getByText("Point de commande")).toBeInTheDocument();
    expect(within(sheet).getByText(/7,0 j ± 1,5 j/)).toBeInTheDocument();
    expect(within(sheet).getByRole("img", { name: /2 jours de rupture/ })).toBeInTheDocument();
    const table = within(sheet).getByRole("table", {
      name: "Politique recommandée et seuil actuel",
    });
    expect(within(table).getByText("99,5 %")).toBeInTheDocument();
    expect(within(table).getByText("96,2 %")).toBeInTheDocument();
  });

  it("explains how to get recommendations before the first run", async () => {
    server.use(
      http.get(`${API}/analytics/recommendations/summary`, () => HttpResponse.json(EMPTY_SUMMARY)),
    );
    renderView();

    expect(
      await screen.findByText("Le réapprovisionnement n'a pas encore été calculé"),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Créer les commandes/ })).not.toBeInTheDocument();
  });
});

describe("CoverBar", () => {
  it("describes the cover against the lead time", () => {
    renderWithProviders(<CoverBar cover="12.5" leadTime="7.0" priority="LOW" />);
    expect(
      screen.getByRole("img", { name: /^Couverture 12,5\sj pour un délai de 7,0\sj$/ }),
    ).toBeInTheDocument();
  });
});
