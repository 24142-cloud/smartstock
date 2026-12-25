import { describe, expect, it } from "vitest";

import { isAdminOnly, landingPath, NAV_GROUPS, navGroupsFor } from "./nav";

const titles = (role: "ADMIN" | "MANAGER", includeUnbuilt = false) =>
  navGroupsFor(role, { includeUnbuilt }).flatMap((group) => group.items.map((item) => item.title));

describe("navigation by role", () => {
  it("hides the Administration group from a gestionnaire", () => {
    expect(
      navGroupsFor("MANAGER", { includeUnbuilt: true }).map((group) => group.title),
    ).not.toContain("Administration");
    expect(navGroupsFor("ADMIN", { includeUnbuilt: true }).map((group) => group.title)).toContain(
      "Administration",
    );
  });

  it("lists only the pages that exist (no dead link)", () => {
    const stock = [
      "Produits",
      "Catégories",
      "Mouvements",
      "Alertes",
      "Fournisseurs",
      "Commandes",
      "Réapprovisionnement",
    ];
    const pilotage = ["Tableau de bord", "Rapports"];
    const intelligence = ["Prévisions", "Anomalies", "Classification ABC/XYZ", "Analyses"];
    expect(titles("ADMIN")).toEqual([
      ...pilotage,
      ...stock,
      ...intelligence,
      "Utilisateurs",
      "Paramètres",
      "Journal",
    ]);
    expect(titles("MANAGER")).toEqual([...pilotage, ...stock, ...intelligence]);
    for (const group of navGroupsFor("ADMIN")) expect(group.items.length).toBeGreaterThan(0);
  });

  it("keeps every planned page for the /design preview", () => {
    const planned = NAV_GROUPS.flatMap((group) => group.items).length;
    expect(titles("ADMIN", true)).toHaveLength(planned);
  });

  it("lands both roles on the dashboard", () => {
    expect(landingPath("ADMIN")).toBe("/tableau-de-bord");
    expect(landingPath("MANAGER")).toBe("/tableau-de-bord");
  });

  it("knows the administrator pages and their sub-pages", () => {
    expect(isAdminOnly("/utilisateurs")).toBe(true);
    expect(isAdminOnly("/utilisateurs/4/modifier")).toBe(true);
    expect(isAdminOnly("/parametres")).toBe(true);
    expect(isAdminOnly("/compte")).toBe(false);
    expect(isAdminOnly("/produits/nouveau")).toBe(true);
    expect(isAdminOnly("/produits/12/modifier")).toBe(true);
    expect(isAdminOnly("/fournisseurs/3/modifier")).toBe(true);
    expect(isAdminOnly("/produits")).toBe(false);
    // Both roles create, edit and receive purchase orders.
    expect(isAdminOnly("/commandes/nouveau")).toBe(false);
    expect(isAdminOnly("/commandes/311/modifier")).toBe(false);
    expect(isAdminOnly("/produits/12")).toBe(false);
    expect(isAdminOnly("/fournisseurs/3")).toBe(false);
    expect(isAdminOnly("/utilisateurs-archives")).toBe(false);
  });
});
