import { screen, waitFor } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { router } from "@/test/next-navigation";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { ProductForm } from "./product-form";
import { API, CATEGORY, page, PRODUCT_DETAIL, SUPPLIER } from "./test-data";

vi.mock("next/navigation", () => import("@/test/next-navigation"));

beforeEach(() => {
  router.push.mockClear();
  server.use(
    http.get(`${API}/categories`, () => HttpResponse.json(page([CATEGORY]))),
    http.get(`${API}/suppliers`, () => HttpResponse.json(page([SUPPLIER]))),
  );
});

async function pick(user: UserEvent, field: string, option: string) {
  await user.click(screen.getByRole("combobox", { name: new RegExp(`^${field}`) }));
  await user.click(await screen.findByRole("option", { name: new RegExp(option) }));
}

async function fillValidProduct(user: UserEvent) {
  await user.type(screen.getByLabelText(/^Nom du produit/), "Jus d'orange 1 L");
  await user.type(screen.getByLabelText(/^Référence/), "boi-00031");
  await pick(user, "Catégorie", "Boissons");
  await pick(user, "Fournisseur", "Sahel Distribution");
  await user.type(screen.getByLabelText(/^Prix unitaire/), "95,5");
  await user.type(screen.getByLabelText(/^Seuil minimal/), "12");
}

describe("ProductForm", () => {
  it("sends the API's format: uppercase reference, decimal price, no quantity", async () => {
    let sent: unknown;
    server.use(
      http.post(`${API}/products`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ ...PRODUCT_DETAIL, id: 31 }, { status: 201 });
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<ProductForm />);

    await fillValidProduct(user);
    await user.click(screen.getByRole("button", { name: "Créer le produit" }));

    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/produits/31"));
    expect(sent).toEqual({
      name: "Jus d'orange 1 L",
      reference: "BOI-00031",
      description: "",
      category: 1,
      supplier: 3,
      unit_price: "95.50",
      min_threshold: 12,
      lead_time_days: null,
    });
    expect(screen.queryByLabelText(/Quantité/)).not.toBeInTheDocument();
  });

  it("checks the required fields before calling the API", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ProductForm />);

    await user.type(screen.getByLabelText(/^Prix unitaire/), "-4");
    await user.click(screen.getByRole("button", { name: "Créer le produit" }));

    expect(await screen.findByText("Saisissez le nom du produit.")).toBeInTheDocument();
    expect(screen.getByText("Choisissez une catégorie.")).toBeInTheDocument();
    expect(screen.getByText("Choisissez un fournisseur.")).toBeInTheDocument();
    expect(screen.getByText("Saisissez un prix, par exemple 450 ou 450,50.")).toBeInTheDocument();
  });

  it("puts the API's errors on the right fields", async () => {
    server.use(
      http.post(`${API}/products`, () =>
        HttpResponse.json(
          {
            type: "validation_error",
            detail: "Certaines données sont invalides.",
            errors: {
              reference: ["Cette référence est déjà utilisée."],
              category: [
                "La catégorie « Boissons » est archivée : restaurez-la ou choisissez-en une autre.",
              ],
            },
          },
          { status: 400 },
        ),
      ),
    );
    const user = userEvent.setup();
    renderWithProviders(<ProductForm />);

    await fillValidProduct(user);
    await user.click(screen.getByRole("button", { name: "Créer le produit" }));

    expect(await screen.findByText("Cette référence est déjà utilisée.")).toBeInTheDocument();
    expect(screen.getByLabelText(/^Référence/)).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("combobox", { name: /^Catégorie/ })).toHaveAttribute(
      "aria-invalid",
      "true",
    );
    expect(router.push).not.toHaveBeenCalled();
  });

  it("edits a product with a PATCH and keeps its values", async () => {
    let sent: Record<string, unknown> = {};
    server.use(
      http.patch(`${API}/products/12`, async ({ request }) => {
        sent = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ ...PRODUCT_DETAIL, min_threshold: 30 });
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<ProductForm product={PRODUCT_DETAIL} />);

    expect(screen.getByLabelText(/^Prix unitaire/)).toHaveValue("180,00");
    const threshold = screen.getByLabelText(/^Seuil minimal/);
    await user.clear(threshold);
    await user.type(threshold, "30");
    await user.click(screen.getByRole("button", { name: "Enregistrer" }));

    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/produits/12"));
    expect(sent).toMatchObject({ min_threshold: 30, unit_price: "180.00", category: 1 });
  });

  it("says what to create first on an empty catalog", async () => {
    server.use(
      http.get(`${API}/categories`, () => HttpResponse.json(page([]))),
      http.get(`${API}/suppliers`, () => HttpResponse.json(page([]))),
    );
    renderWithProviders(<ProductForm />);

    expect(await screen.findByRole("link", { name: "une catégorie" })).toHaveAttribute(
      "href",
      "/categories",
    );
    expect(screen.getByRole("link", { name: "un fournisseur" })).toHaveAttribute(
      "href",
      "/fournisseurs/nouveau",
    );
  });
});
