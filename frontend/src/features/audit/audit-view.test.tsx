import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { API, page } from "@/features/catalog/test-data";
import { navigation, router } from "@/test/next-navigation";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import type { AuditEntry, AuditEntryDetail } from "./api";
import { AuditView } from "./audit-view";

vi.mock("next/navigation", () => import("@/test/next-navigation"));

const UPDATE: AuditEntry = {
  id: 42,
  actor: { id: 1, full_name: "Mariem Sidi" },
  action: "UPDATE",
  action_display: "Modification",
  target_type: "catalog.product",
  target_type_display: "Produit",
  target_id: 7,
  target_repr: "ALI-001 — Riz brisé, sac de 50 kg",
  changes: {},
  ip: "192.168.1.20",
  created_at: "2026-12-24T10:15:00Z",
};
const FAILED_LOGIN: AuditEntry = {
  ...UPDATE,
  id: 41,
  actor: null,
  action: "LOGIN_FAILED",
  action_display: "Échec de connexion",
  target_type: "",
  target_type_display: "",
  target_id: null,
  target_repr: "inconnu@exemple.mr",
  ip: "10.0.0.8",
};
const DETAIL: AuditEntryDetail = {
  ...UPDATE,
  change_rows: [
    { field: "category", label: "Catégorie", before: "Épicerie", after: "Ménage" },
    { field: "unit_price", label: "Prix unitaire", before: "120,00", after: "125,50" },
  ],
};

let requests: URL[] = [];

beforeEach(() => {
  requests = [];
  navigation.pathname = "/journal";
  navigation.search = new URLSearchParams();
  router.replace.mockReset();
  server.use(
    http.get(`${API}/audit-logs`, ({ request }) => {
      requests.push(new URL(request.url));
      return HttpResponse.json(page([UPDATE, FAILED_LOGIN]));
    }),
    http.get(`${API}/audit-logs/:id`, () => HttpResponse.json(DETAIL)),
    http.get(`${API}/users`, () => HttpResponse.json(page([{ id: 1, full_name: "Mariem Sidi" }]))),
  );
});

describe("AuditView", () => {
  it("lists who did what, a system action without an author", async () => {
    renderWithProviders(<AuditView />);

    const table = await screen.findByRole("table", { name: "Journal d'audit" });
    await within(table).findByText("Modification");
    const rows = within(table).getAllByRole("row");
    expect(rows[1]).toHaveTextContent("24/12/2026 10:15");
    expect(rows[1]).toHaveTextContent("Mariem Sidi");
    expect(rows[1]).toHaveTextContent("ALI-001 — Riz brisé, sac de 50 kg");
    expect(rows[2]).toHaveTextContent("Système");
    expect(rows[2]).toHaveTextContent("Échec de connexion");
    expect(screen.getByText(/2 actions enregistrées/)).toBeInTheDocument();
  });

  it("sends the filters of the URL to the API", async () => {
    navigation.search = new URLSearchParams(
      "auteur=1&action=UPDATE&objet=catalog.product&du=2026-12-01&au=2026-12-24",
    );
    renderWithProviders(<AuditView />);

    await waitFor(() => expect(requests).toHaveLength(1));
    const params = requests[0]!.searchParams;
    expect(params.getAll("actor")).toEqual(["1"]);
    expect(params.getAll("action")).toEqual(["UPDATE"]);
    expect(params.getAll("target_type")).toEqual(["catalog.product"]);
    expect(params.get("date_from")).toBe("2026-12-01");
    expect(params.get("date_to")).toBe("2026-12-24");
  });

  it("opens an entry in the URL, so it can be shared", async () => {
    const user = userEvent.setup();
    renderWithProviders(<AuditView />);

    const button = await screen.findByRole("button", { name: /Détails : Modification/ });
    await user.click(button);

    expect(router.replace).toHaveBeenCalledWith("/journal?entree=42", { scroll: false });
  });

  it("shows the before / after values of the entry in the side sheet", async () => {
    navigation.search = new URLSearchParams("entree=42");
    renderWithProviders(<AuditView />);

    const sheet = await screen.findByRole("dialog");
    const changes = await within(sheet).findByRole("table", {
      name: "Valeurs avant et après l'action",
    });
    const rows = within(changes).getAllByRole("row");
    expect(rows[0]).toHaveTextContent("ChampAvantAprès");
    expect(rows[1]).toHaveTextContent("CatégorieÉpicerieMénage");
    expect(rows[2]).toHaveTextContent("Prix unitaire120,00125,50");
    expect(within(sheet).getByRole("link", { name: UPDATE.target_repr })).toHaveAttribute(
      "href",
      "/produits/7",
    );
  });
});
