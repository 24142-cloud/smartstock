import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SessionProvider, type SessionUser } from "@/lib/auth/session";
import { navigation, router } from "@/test/next-navigation";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { ProductsView } from "./products-view";
import { API, CATEGORY, page, PRODUCT, SUPPLIER } from "./test-data";

vi.mock("next/navigation", () => import("@/test/next-navigation"));

const USERS: Record<"ADMIN" | "MANAGER", SessionUser> = {
  ADMIN: {
    id: 1,
    email: "admin@smartstock.mr",
    first_name: "Mariem",
    last_name: "Sidi",
    full_name: "Mariem Sidi",
    phone: "",
    role: "ADMIN",
    role_display: "Administrateur",
    last_login: null,
  },
  MANAGER: {
    id: 2,
    email: "gestionnaire@smartstock.mr",
    first_name: "Ahmed",
    last_name: "Vall",
    full_name: "Ahmed Vall",
    phone: "",
    role: "MANAGER",
    role_display: "Gestionnaire de stock",
    last_login: null,
  },
};

let productRequests: URL[] = [];

function serve(products = [PRODUCT]) {
  server.use(
    http.get(`${API}/products`, ({ request }) => {
      productRequests.push(new URL(request.url));
      return HttpResponse.json(page(products));
    }),
    http.get(`${API}/categories`, () => HttpResponse.json(page([CATEGORY]))),
    http.get(`${API}/suppliers`, () => HttpResponse.json(page([SUPPLIER]))),
  );
}

function renderAs(role: "ADMIN" | "MANAGER") {
  return renderWithProviders(
    <SessionProvider user={USERS[role]}>
      <ProductsView />
    </SessionProvider>,
  );
}

beforeEach(() => {
  productRequests = [];
  navigation.pathname = "/produits";
  navigation.search = new URLSearchParams();
  router.replace.mockClear();
  router.push.mockClear();
});
afterEach(() => {
  navigation.search = new URLSearchParams();
});

describe("ProductsView", () => {
  it("shows each product with its stock, status and price, in French format", async () => {
    serve();
    renderAs("ADMIN");

    const row = (await screen.findByText(PRODUCT.name)).closest("tr")!;
    expect(within(row).getByText("BOI-00012")).toBeInTheDocument();
    expect(within(row).getByText("Stock faible")).toBeInTheDocument();
    expect(within(row).getByText("seuil 20")).toBeInTheDocument();
    expect(within(row).getByText(/^180,00\sMRU$/)).toBeInTheDocument();
    expect(screen.getByText("1 produit.")).toBeInTheDocument();
    // The latest ABC/XYZ class; days of cover come with the replenishment module.
    expect(within(row).getByText("BY")).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: /Couverture/ })).toBeNull();
  });

  it("gives the administrator the write actions", async () => {
    serve();
    const user = userEvent.setup();
    renderAs("ADMIN");

    expect(screen.getByRole("link", { name: "Nouveau produit" })).toHaveAttribute(
      "href",
      "/produits/nouveau",
    );
    await user.click(await screen.findByRole("button", { name: `Actions pour ${PRODUCT.name}` }));
    expect(screen.getByRole("menuitem", { name: "Modifier" })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: "Archiver" })).toBeInTheDocument();
  });

  it("gives the gestionnaire read-only access", async () => {
    serve();
    const user = userEvent.setup();
    renderAs("MANAGER");

    await user.click(await screen.findByRole("button", { name: `Actions pour ${PRODUCT.name}` }));
    expect(screen.getByRole("menuitem", { name: "Voir la fiche" })).toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: "Modifier" })).toBeNull();
    expect(screen.queryByRole("menuitem", { name: "Archiver" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Nouveau produit" })).toBeNull();
  });

  it("maps the URL's filters to the API's query parameters", async () => {
    navigation.search = new URLSearchParams(
      "q=eau&categorie=1&categorie=4&etat=low&etat=out&archives=1&tri=-stock_value&page=2",
    );
    serve();
    renderAs("ADMIN");

    await waitFor(() => expect(productRequests.length).toBeGreaterThan(0));
    const query = productRequests[0]!.searchParams;
    expect(query.get("search")).toBe("eau");
    expect(query.get("category")).toBe("1,4");
    expect(query.get("stock_status")).toBe("low,out");
    expect(query.get("is_active")).toBe("false");
    expect(query.get("ordering")).toBe("-stock_value");
    expect(query.get("page")).toBe("2");
    expect(await screen.findByRole("button", { name: /Retirer.*Boissons/ })).toBeInTheDocument();
  });

  it("filters by ABC and XYZ class", async () => {
    navigation.search = new URLSearchParams("abc=A&abc=B&xyz=Z");
    serve();
    renderAs("MANAGER");

    await waitFor(() => expect(productRequests.length).toBeGreaterThan(0));
    const query = productRequests[0]!.searchParams;
    expect(query.get("abc_class")).toBe("A,B");
    expect(query.get("xyz_class")).toBe("Z");
    expect(await screen.findByRole("button", { name: /Retirer.*Classe Z/ })).toBeInTheDocument();
  });

  it("writes a chosen filter in the URL and goes back to page 1", async () => {
    navigation.search = new URLSearchParams("page=3");
    serve();
    const user = userEvent.setup();
    renderAs("ADMIN");

    const filters = await screen.findAllByRole("button", { name: /État du stock/ });
    await user.click(filters[0]!);
    await user.click(await screen.findByRole("option", { name: /Rupture/ }));

    expect(router.replace).toHaveBeenLastCalledWith("/produits?etat=out", { scroll: false });
  });

  it("invites the administrator to create the first product", async () => {
    serve([]);
    renderAs("ADMIN");

    expect(await screen.findByText("Aucun produit pour l'instant")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Nouveau produit" })).toHaveLength(2);
  });

  it("tells the gestionnaire who adds products", async () => {
    serve([]);
    renderAs("MANAGER");

    expect(
      await screen.findByText(/Un administrateur ajoute les produits du catalogue/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Nouveau produit" })).toBeNull();
  });
});
