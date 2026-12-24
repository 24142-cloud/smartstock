import { screen, waitFor, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { API, page, PRODUCT, SUPPLIER } from "@/features/catalog/test-data";
import { router } from "@/test/next-navigation";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { OrderForm } from "./order-form";
import { LEAD_TIME, OIL, ORDER, TEA } from "./test-data";

vi.mock("next/navigation", () => import("@/test/next-navigation"));

const OTHER_SUPPLIER = { ...SUPPLIER, id: 9, name: "Comptoir du Fleuve" };

beforeEach(() => {
  router.push.mockClear();
  server.use(
    http.get(`${API}/suppliers`, () => HttpResponse.json(page([OTHER_SUPPLIER, SUPPLIER]))),
    http.get(`${API}/suppliers/:id/lead-time-stats`, () => HttpResponse.json(LEAD_TIME)),
  );
});

/** A product name as a literal pattern (names contain parentheses). */
const escaped = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

async function pick(user: UserEvent, field: RegExp, option: string) {
  await user.click(screen.getByRole("combobox", { name: field }));
  await user.click(await screen.findByRole("option", { name: new RegExp(escaped(option)) }));
}

describe("OrderForm", () => {
  it("offers only the supplier's products, prefills the cost and totals the order", async () => {
    let sent: unknown;
    server.use(
      http.post(`${API}/purchase-orders`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ ...ORDER, status: "PENDING" }, { status: 201 });
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<OrderForm products={[PRODUCT, OIL, TEA]} />);

    await pick(user, /^Fournisseur/, "Sahel Distribution");
    expect(await screen.findByText(/d'après le délai mesuré de 8 jours/)).toBeInTheDocument();
    await user.click(screen.getByRole("combobox", { name: "Produit, ligne 1" }));
    const options = await screen.findAllByRole("option");
    expect(options.map((option) => option.textContent)).toEqual([
      expect.stringContaining(PRODUCT.name),
      expect.stringContaining(OIL.name),
    ]);
    await user.click(screen.getByRole("option", { name: new RegExp(escaped(OIL.name)) }));
    expect(screen.getByLabelText("Coût unitaire, ligne 1")).toHaveValue("405,00");
    await user.type(screen.getByLabelText("Quantité, ligne 1"), "60");

    await user.click(screen.getByRole("button", { name: "Ajouter une ligne" }));
    await pick(user, /^Produit, ligne 2/, PRODUCT.name);
    await user.type(screen.getByLabelText("Quantité, ligne 2"), "200");
    const cost = screen.getByLabelText("Coût unitaire, ligne 2");
    await user.clear(cost);
    await user.type(cost, "175,5");

    expect(screen.getByLabelText("Total de la ligne 2")).toHaveTextContent(/35\s100,00/);
    expect(screen.getByTestId("order-total")).toHaveTextContent(/59\s400,00\sMRU/);

    await user.click(screen.getByRole("button", { name: "Créer la commande" }));
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/commandes/311"));
    expect(sent).toEqual({
      supplier: 3,
      expected_at: null,
      notes: "",
      lines: [
        { product: OIL.id, quantity: 60, unit_cost: "405.00" },
        { product: PRODUCT.id, quantity: 200, unit_cost: "175.50" },
      ],
    });
  });

  it("starts from an alert's product and shows the API's refusal on its line", async () => {
    server.use(
      http.post(`${API}/purchase-orders`, () =>
        HttpResponse.json(
          {
            type: "validation_error",
            detail: "Certaines informations sont invalides.",
            errors: {
              lines: { "0": { product: ["Ce produit n'est pas fourni par Sahel Distribution."] } },
            },
          },
          { status: 400 },
        ),
      ),
    );
    const user = userEvent.setup();
    renderWithProviders(<OrderForm products={[PRODUCT, OIL]} prefill={{ product: PRODUCT }} />);

    expect(screen.getByRole("combobox", { name: "Produit, ligne 1" })).toHaveTextContent(
      PRODUCT.name,
    );
    expect(screen.getByLabelText("Coût unitaire, ligne 1")).toHaveValue("180,00");
    await user.type(screen.getByLabelText("Quantité, ligne 1"), "40");
    await user.click(screen.getByRole("button", { name: "Créer la commande" }));

    expect(
      await screen.findByText("Ce produit n'est pas fourni par Sahel Distribution."),
    ).toBeInTheDocument();
    expect(router.push).not.toHaveBeenCalled();
  });

  it("refuses the same product twice before calling the API", async () => {
    const user = userEvent.setup();
    renderWithProviders(<OrderForm products={[PRODUCT, OIL]} prefill={{ product: PRODUCT }} />);

    await user.type(screen.getByLabelText("Quantité, ligne 1"), "5");
    await user.click(screen.getByRole("button", { name: "Ajouter une ligne" }));
    await pick(user, /^Produit, ligne 2/, PRODUCT.name);
    await user.type(screen.getByLabelText("Quantité, ligne 2"), "5");
    await user.click(screen.getByRole("button", { name: "Créer la commande" }));

    const lines = screen.getByRole("list", { name: "Lignes de la commande" });
    expect(
      await within(lines).findByText("Ce produit figure déjà sur la commande (ligne 1)."),
    ).toBeInTheDocument();
  });
});
