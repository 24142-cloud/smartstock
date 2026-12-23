import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { SessionProvider, type SessionUser } from "@/lib/auth/session";
import { navigation } from "@/test/next-navigation";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { CategoriesView } from "./categories-view";
import { API, CATEGORY, page, PRODUCT } from "./test-data";

vi.mock("next/navigation", () => import("@/test/next-navigation"));

const ADMIN: SessionUser = {
  id: 1,
  email: "admin@smartstock.mr",
  first_name: "Mariem",
  last_name: "Sidi",
  full_name: "Mariem Sidi",
  phone: "",
  role: "ADMIN",
  role_display: "Administrateur",
  last_login: null,
};

beforeEach(() => {
  navigation.pathname = "/categories";
  navigation.search = new URLSearchParams();
  server.use(http.get(`${API}/categories`, () => HttpResponse.json(page([CATEGORY]))));
});

async function deleteBoissons() {
  const user = userEvent.setup();
  renderWithProviders(
    <SessionProvider user={ADMIN}>
      <CategoriesView />
    </SessionProvider>,
  );
  await user.click(await screen.findByRole("button", { name: "Actions pour Boissons" }));
  await user.click(screen.getByRole("menuitem", { name: "Supprimer" }));
  const dialog = screen.getByRole("alertdialog");
  await user.click(within(dialog).getByRole("button", { name: "Supprimer la catégorie" }));
}

describe("CategoriesView", () => {
  it("shows each category with its number of active products", async () => {
    renderWithProviders(
      <SessionProvider user={ADMIN}>
        <CategoriesView />
      </SessionProvider>,
    );
    const row = (await screen.findByRole("button", { name: "Boissons" })).closest("tr")!;
    expect(within(row).getByText("2")).toBeInTheDocument();
    expect(within(row).getByText("Eaux, jus et sodas")).toBeInTheDocument();
  });

  it("deletes an empty category", async () => {
    server.use(http.delete(`${API}/categories/1`, () => new HttpResponse(null, { status: 204 })));
    await deleteBoissons();
    expect(await screen.findByText("Catégorie supprimée")).toBeInTheDocument();
  });

  it("says when a category with history is archived instead", async () => {
    server.use(
      http.delete(`${API}/categories/1`, () =>
        HttpResponse.json({ result: "archived", object: { ...CATEGORY, is_active: false } }),
      ),
    );
    await deleteBoissons();
    expect(await screen.findByText("Catégorie archivée")).toBeInTheDocument();
    expect(screen.getByText(/elle est archivée plutôt que supprimée/)).toBeInTheDocument();
  });

  it("shows the API's refusal with the number of active products", async () => {
    const message =
      "Impossible de supprimer cette catégorie : 2 produits actifs y sont rattachés. Archivez-les ou changez-les de catégorie.";
    server.use(
      http.delete(`${API}/categories/1`, () =>
        HttpResponse.json({ type: "conflict", detail: message, errors: {} }, { status: 409 }),
      ),
    );
    await deleteBoissons();
    expect(await screen.findByText("Suppression impossible")).toBeInTheDocument();
    expect(screen.getByText(message)).toBeInTheDocument();
  });

  it("lists the products of a category in a side sheet", async () => {
    server.use(
      http.get(`${API}/categories/1/products`, () => HttpResponse.json(page([PRODUCT], 14))),
    );
    const user = userEvent.setup();
    renderWithProviders(
      <SessionProvider user={ADMIN}>
        <CategoriesView />
      </SessionProvider>,
    );

    await user.click(await screen.findByRole("button", { name: "Boissons" }));
    const sheet = await screen.findByRole("dialog");
    expect(await within(sheet).findByText(PRODUCT.name)).toBeInTheDocument();
    expect(within(sheet).getByText("14 produits actifs.")).toBeInTheDocument();
    expect(within(sheet).getByRole("link", { name: "Voir les 14 produits" })).toHaveAttribute(
      "href",
      "/produits?categorie=1",
    );
  });
});
