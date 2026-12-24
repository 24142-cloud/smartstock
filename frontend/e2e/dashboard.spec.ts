import type { Page } from "@playwright/test";

import {
  ACCOUNTS,
  createCatalog,
  expect,
  expectAccessible,
  signIn,
  STORAGE,
  test,
  uniqueTag,
} from "./fixtures";

type Kpis = {
  active_products: number;
  categories: number;
  suppliers: number;
  out_of_stock: number;
  low_stock: number;
  open_orders: number;
};

/** The numbers the page must show, read from the API through the session. */
async function kpis(page: Page): Promise<Kpis> {
  const response = await page.request.get("/api/backend/dashboard/summary");
  expect(response.ok()).toBe(true);
  return ((await response.json()) as { kpis: Kpis }).kpis;
}

/** 1234 → « 1 234 » (no-break space), as `lib/format.ts` writes it. */
const fr = (value: number) => new Intl.NumberFormat("fr-FR").format(value).replace(/\s/g, "\u00a0");

const tile = (page: Page, label: string) =>
  page
    .getByRole("region", { name: "Indicateurs" })
    .getByRole("link", { name: new RegExp(`^${label}`) });

for (const role of ["admin", "manager"] as const) {
  test(`${role === "admin" ? "l'administrateur" : "le gestionnaire"} arrive sur le tableau de bord, avec les chiffres de l'API`, async ({
    page,
    problems,
  }) => {
    await signIn(page, ACCOUNTS[role].email);

    await expect(page).toHaveURL(/\/tableau-de-bord$/);
    const firstName = ACCOUNTS[role].name.split(" ")[0];
    await expect(
      page.getByRole("heading", { level: 1, name: `Bonjour ${firstName}` }),
    ).toBeVisible();
    await expect(page.getByText(/^Situation au \d{2}\/\d{2}\/\d{4} à \d{2}:\d{2}$/)).toBeVisible();

    const expected = await kpis(page);
    await expect(tile(page, "Produits actifs")).toContainText(fr(expected.active_products));
    await expect(tile(page, "Catégories")).toContainText(fr(expected.categories));
    await expect(tile(page, "Fournisseurs")).toContainText(fr(expected.suppliers));
    await expect(tile(page, "En rupture")).toContainText(fr(expected.out_of_stock));
    await expect(tile(page, "Stock faible")).toContainText(fr(expected.low_stock));
    await expect(page.getByText("Commandes en cours", { exact: true }).locator("..")).toContainText(
      fr(expected.open_orders),
    );
    for (const title of [
      "Mouvements de stock",
      "À traiter",
      "Produits les plus demandés",
      "Produits les moins demandés",
      "Dernières opérations",
    ]) {
      await expect(page.getByRole("heading", { level: 2, name: title })).toBeVisible();
    }
    // The sidebar starts with the dashboard.
    const sidebar = page.getByRole("navigation", { name: "Navigation principale" });
    await expect(sidebar.getByRole("link").first()).toHaveAccessibleName("Tableau de bord");
    expect(problems).toEqual([]);
  });
}

test.describe("administrateur", () => {
  test.use({ storageState: STORAGE.admin });

  test("la période change le graphique et les classements", async ({ page, problems }) => {
    await page.goto("/tableau-de-bord");
    const chart = page.getByRole("img", { name: /^Entrées et sorties/ });
    await expect(chart).toHaveAccessibleName(/par jour sur les 30 derniers jours/);

    const months = page.waitForResponse((response) =>
      response.url().includes("dashboard/movements-chart?period=12m"),
    );
    const year = page.waitForResponse((response) =>
      response.url().includes("dashboard/top-products?order=most&days=365"),
    );
    await page.getByRole("radio", { name: "12 mois" }).click();
    await Promise.all([months, year]);

    await expect(page).toHaveURL(/\?periode=12m$/);
    await expect(chart).toHaveAccessibleName(/par mois sur les 12 derniers mois/);
    await expect(page.getByText("Sorties sur les 12 derniers mois")).toBeVisible();
    await expect(page.getByText("Ventes et usage interne, 12 derniers mois.")).toBeVisible();

    // The period is kept in the URL: reloading keeps it.
    await page.reload();
    await expect(page.getByRole("radio", { name: "12 mois" })).toHaveAttribute("data-state", "on");
    await page.getByRole("radio", { name: "7 j" }).click();
    await expect(chart).toHaveAccessibleName(/par jour sur les 7 derniers jours/);
    expect(problems).toEqual([]);
  });

  test("une tuile ouvre la liste filtrée", async ({ page, problems }) => {
    // A new product has no stock: one more product in rupture.
    const { product } = await createCatalog(
      page.request,
      test.info().project.use.baseURL!,
      uniqueTag(),
    );
    await page.goto("/tableau-de-bord");
    const expected = await kpis(page);
    expect(expected.out_of_stock).toBeGreaterThan(0);

    await tile(page, "En rupture").click();

    await expect(page).toHaveURL(/\/produits\?etat=out$/);
    await expect(page.getByRole("heading", { level: 1, name: "Produits" })).toBeVisible();
    const rows = page
      .getByRole("table")
      .getByRole("row")
      .filter({ hasNot: page.getByRole("columnheader") });
    await expect(rows.first()).toContainText("Rupture");
    await page.getByRole("searchbox").fill(product.reference as string);
    await expect(rows).toHaveCount(1);
    await expect(rows.first()).toContainText("Rupture");

    await page.goto("/tableau-de-bord");
    await tile(page, "Stock faible").click();
    await expect(page).toHaveURL(/\/produits\?etat=low$/);
    expect(problems).toEqual([]);
  });

  test("« Enregistrer une sortie » ouvre la fiche de mouvement sur Sortie", async ({ page }) => {
    await page.goto("/tableau-de-bord");
    await page.getByRole("button", { name: "Enregistrer une sortie" }).click();
    const sheet = page.getByRole("dialog");
    await expect(sheet).toBeVisible();
    await expect(sheet.getByRole("radio", { name: "Sortie" })).toHaveAttribute("data-state", "on");
  });
});

for (const theme of ["light", "dark"] as const) {
  test.describe(`accessibilité du tableau de bord (${theme === "light" ? "clair" : "sombre"})`, () => {
    test.use({ storageState: STORAGE.admin, colorScheme: theme });

    test("/tableau-de-bord", async ({ page }) => {
      await page.goto("/tableau-de-bord");
      await expect(page.getByRole("heading", { level: 1, name: /^Bonjour/ })).toBeVisible();
      await expect(page.getByRole("img", { name: /^Entrées et sorties/ })).toBeVisible();
      await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
      await expectAccessible(page);
    });
  });
}
