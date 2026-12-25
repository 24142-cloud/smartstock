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
      "\ufeffRéférence;Produit;Catégorie;Fournisseur;État du stock;Stock;Seuil minimal;Prix unitaire (MRU);Valeur du stock (MRU);Classe ABC/XYZ",
    );
    expect(lines[1]).toBe(
      "BOI-00012;Eau minérale 1,5 L (pack de 6);Boissons;Sahel Distribution;Stock faible;14;20;180,00;2520,00;BY",
    );
    // A value with a separator or a quote is quoted, its quotes doubled.
    expect(lines[2]).toContain('HYG-00004;"Savon ""Douceur""; 4 x 100 g";');
    expect(csv.endsWith("\r\n")).toBe(true);
  });

  it("keeps a text that starts like a formula as text", () => {
    const csv = productsToCsv([
      { ...PRODUCT, name: '=HYPERLINK("http://exemple.test";"Voir")', reference: "+REF-1" },
      { ...PRODUCT, name: "-10 % savon", reference: "@REF-2" },
    ]);
    const [, first, second] = csv.split("\r\n");

    expect(first).toBe(
      `'+REF-1;"'=HYPERLINK(""http://exemple.test"";""Voir"")";Boissons;Sahel Distribution;Stock faible;14;20;180,00;2520,00;BY`,
    );
    expect(second?.startsWith("'@REF-2;'-10 % savon;")).toBe(true);
  });
});
