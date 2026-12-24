import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { API, page } from "@/features/catalog/test-data";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { filenameOf, joined, type Report } from "./api";
import { formatCell } from "./report-preview";
import { ReportsView } from "./reports-view";

const STOCK_STATE: Report = {
  slug: "etat-du-stock",
  title: "État du stock",
  description: "Quantité, seuil, valeur et état de chaque produit actif.",
  company_name: "Comptoir Ennour",
  currency: "MRU",
  generated_at: "2026-12-24T14:05:00Z",
  period: null,
  filters: [],
  totals: [
    { key: "products", label: "Produits", value: 2, kind: "int" },
    { key: "stock_value", label: "Valeur du stock", value: "1560.00", kind: "money" },
  ],
  table: {
    key: "products",
    title: "Produits",
    columns: [
      { key: "reference", label: "Référence", kind: "code", choices: null },
      { key: "name", label: "Produit", kind: "text", choices: null },
      { key: "quantity", label: "Stock", kind: "int", choices: null },
      { key: "stock_value", label: "Valeur", kind: "money", choices: null },
      {
        key: "status",
        label: "État",
        kind: "choice",
        choices: { ok: "En stock", low: "Stock faible", out: "Rupture" },
      },
    ],
    rows: [
      { reference: "ALI-001", name: "Riz", quantity: 1300, stock_value: "1300.00", status: "ok" },
      { reference: "MEN-003", name: "Sucre", quantity: 0, stock_value: "0.00", status: "out" },
    ],
    row_count: 250,
    rows_truncated: true,
    empty: "Aucun produit actif pour ces filtres.",
  },
  sections: [
    {
      key: "categories",
      title: "Par catégorie",
      columns: [
        { key: "category", label: "Catégorie", kind: "text", choices: null },
        { key: "share", label: "Part de la valeur", kind: "percent", choices: null },
      ],
      rows: [{ category: "Épicerie", share: "0.8333" }],
      row_count: 1,
      rows_truncated: false,
      empty: "Aucune donnée pour ces filtres.",
    },
  ],
  notes: ["Valeur = quantité × prix unitaire actuel."],
};

let requests: URL[] = [];

function serve() {
  server.use(
    http.get(`${API}/categories`, () => HttpResponse.json(page([{ id: 1, name: "Épicerie" }]))),
    http.get(`${API}/suppliers`, () => HttpResponse.json(page([{ id: 4, name: "Sahel" }]))),
    http.get(`${API}/products`, () => HttpResponse.json(page([]))),
    http.get(`${API}/movements/authors`, () => HttpResponse.json([])),
    http.get(`${API}/reports/:kind`, ({ request }) => {
      const url = new URL(request.url);
      requests.push(url);
      const format = url.searchParams.get("format");
      if (format === "pdf") {
        return new HttpResponse(new Uint8Array([0x25, 0x50, 0x44, 0x46]), {
          headers: {
            "Content-Type": "application/pdf",
            "Content-Disposition": 'attachment; filename="etat-du-stock-2026-12-24.pdf"',
          },
        });
      }
      if (format === "xlsx") {
        return HttpResponse.json(
          {
            type: "validation_error",
            detail: "Paramètres invalides.",
            errors: {
              format: ["Trop de lignes pour un fichier Excel : 120 000 lignes, 100 000 au plus."],
            },
          },
          { status: 400 },
        );
      }
      return HttpResponse.json(STOCK_STATE);
    }),
  );
}

const click = vi.fn();

beforeEach(() => {
  requests = [];
  serve();
  URL.createObjectURL = vi.fn(() => "blob:report");
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    click(this.download, this.href);
  });
});

afterEach(() => {
  click.mockReset();
  vi.restoreAllMocks();
});

function card(name: string) {
  return screen.getByRole("region", { name });
}

describe("ReportsView", () => {
  it("shows one card per report, and loads no preview until asked", () => {
    renderWithProviders(<ReportsView />);

    expect(card("État du stock")).toBeInTheDocument();
    expect(card("Performance des produits")).toBeInTheDocument();
    expect(card("Historique des mouvements")).toBeInTheDocument();
    expect(requests).toHaveLength(0);
  });

  it("previews the same table as the file, values formatted like the PDF", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ReportsView />);

    await user.click(within(card("État du stock")).getByRole("button", { name: "Aperçu" }));

    const table = await screen.findByRole("table", { name: "Produits" });
    const rows = within(table).getAllByRole("row");
    expect(rows[0]).toHaveTextContent("Valeur (MRU)");
    expect(rows[1]).toHaveTextContent("ALI-001");
    expect(rows[1]).toHaveTextContent("1 300,00");
    expect(rows[1]).toHaveTextContent("En stock");
    expect(rows[2]).toHaveTextContent("Rupture");
    expect(screen.getByText("Produits (250)")).toBeInTheDocument();
    expect(screen.getByText(/Aperçu des 2 premières lignes sur 250/)).toBeInTheDocument();
    expect(screen.getByText("1 560,00 MRU")).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Par catégorie" })).toHaveTextContent("83,3 %");
    expect(screen.getByText("Valeur = quantité × prix unitaire actuel.")).toBeInTheDocument();
    expect(requests[0]!.pathname).toBe("/api/backend/reports/stock-state");
    expect(requests[0]!.searchParams.get("format")).toBe("json");
  });

  it("sends the default period of the product performance report", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ReportsView />);

    await user.click(
      within(card("Performance des produits")).getByRole("button", { name: "Aperçu" }),
    );

    await waitFor(() => expect(requests).toHaveLength(1));
    const from = requests[0]!.searchParams.get("date_from") ?? "";
    const to = requests[0]!.searchParams.get("date_to") ?? "";
    const days = (Date.parse(to) - Date.parse(from)) / 86_400_000 + 1;
    expect(days).toBe(90);
  });

  it("downloads the PDF through the proxy under the name the API gives", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ReportsView />);

    await user.click(screen.getByRole("button", { name: "Télécharger « État du stock » en PDF" }));

    await waitFor(() =>
      expect(click).toHaveBeenCalledWith("etat-du-stock-2026-12-24.pdf", "blob:report"),
    );
    expect(requests[0]!.searchParams.get("format")).toBe("pdf");
    expect(await screen.findByText("PDF téléchargé")).toBeInTheDocument();
  });

  it("explains a refused file with the API's message", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ReportsView />);

    await user.click(
      screen.getByRole("button", { name: "Télécharger « Historique des mouvements » en Excel" }),
    );

    expect(await screen.findByText("Téléchargement impossible")).toBeInTheDocument();
    expect(screen.getByText(/120 000 lignes, 100 000 au plus/)).toBeInTheDocument();
    expect(click).not.toHaveBeenCalled();
  });
});

describe("report helpers", () => {
  it("joins the selected filter values, or sends nothing", () => {
    expect(joined(["1", "4"])).toBe("1,4");
    expect(joined([])).toBeUndefined();
  });

  it("reads the file name of the response", () => {
    expect(filenameOf('attachment; filename="mouvements-2026-12-24.xlsx"', "x")).toBe(
      "mouvements-2026-12-24.xlsx",
    );
    expect(filenameOf(null, "movements.xlsx")).toBe("movements.xlsx");
  });

  it("formats each kind of value like the files", () => {
    expect(formatCell(-8, "signed_int")).toBe("−8");
    expect(formatCell(25, "signed_int")).toBe("+25");
    expect(formatCell("-83715.00", "money")).toBe("−83\u00a0715,00");
    expect(formatCell("2.45", "decimal")).toBe("2,5");
    expect(formatCell("0.1", "percent")).toBe("10,0\u00a0%");
    expect(formatCell("2026-12-16", "date")).toBe("16/12/2026");
    expect(formatCell(null, "int")).toBe("—");
    expect(formatCell("SALE", "choice", { SALE: "Vente" })).toBe("Vente");
  });
});
