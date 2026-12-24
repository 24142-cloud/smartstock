import { describe, expect, it } from "vitest";

import { movementsToCsv } from "./movements-csv";
import { MOVEMENT_IN, MOVEMENT_OUT } from "./test-data";

describe("movementsToCsv", () => {
  const lines = movementsToCsv([MOVEMENT_OUT, MOVEMENT_IN])
    .replace(/^\ufeff/, "")
    .split("\r\n");

  it("writes a French header and a signed change of stock", () => {
    expect(lines[0]).toBe(
      "Date de l'opération;Saisi le;Type;Motif;Référence;Produit;Quantité (variation du stock);Stock après;Fournisseur;Saisi par;Commentaire",
    );
    expect(lines[1]).toBe(
      "22/12/2026 10:12;22/12/2026 10:12;Sortie;Vente;BOI-00012;Eau minérale 1,5 L (pack de 6);-8;34;;Ahmed Vall;",
    );
    expect(lines[2]?.split(";").slice(6, 9)).toEqual(["40", "42", "Sahel Distribution"]);
  });

  it("keeps a comment that looks like a formula as text", () => {
    expect(lines[2]?.endsWith(`"'=HYPERLINK(""http://exemple.test"")"`)).toBe(true);
  });
});
