import { describe, expect, it } from "vitest";

import { productsToCsv } from "./products-csv";
import { PRODUCT } from "./test-data";

describe("productsToCsv", () => {
  it("writes a CSV French spreadsheets open as is", () => {
    const csv = productsToCsv([
      PRODUCT,
      { ...PRODUCT, id: 13, name: 'Savon "Douceur"; 4 x 100 g', reference: "HYG-00004" },
    ]);
    const lines = csv.split("\r\n");

    expect(csv.startsWith("\ufeff")).toBe(true);
    expect(lines[0]).toBe(
      "\ufeffRéférence;Produit;Catégorie;Fournisseur;État du stock;Stock;Seuil minimal;Prix unitaire (MRU);Valeur du stock (MRU)",
    );
    expect(lines[1]).toBe(
      "BOI-00012;Eau minérale 1,5 L (pack de 6);Boissons;Sahel Distribution;Stock faible;14;20;180,00;2520,00",
    );
    // A value with a separator or a quote is quoted, its quotes doubled.
    expect(lines[2]).toContain('HYG-00004;"Savon ""Douceur""; 4 x 100 g";');
    expect(csv.endsWith("\r\n")).toBe(true);
  });
});
