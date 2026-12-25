import { createCatalog, expect, STORAGE, test, uniqueTag } from "./fixtures";

// One launch per suite run: a second run of the same module while one is active is a 409.
test.describe.configure({ mode: "serial" });

test.describe("analyses et classification", () => {
  test.describe("administrateur", () => {
    test.use({ storageState: STORAGE.admin });

    test("lance la classification, la suit jusqu'à « Terminée » et filtre la matrice", async ({
      page,
      problems,
    }) => {
      test.setTimeout(150_000);
      const baseURL = test.info().project.use.baseURL!;
      const tag = uniqueTag();
      const { product } = await createCatalog(page.request, baseURL, tag);

      await page.goto("/analyses");
      await expect(page.getByRole("heading", { level: 1, name: "Analyses" })).toBeVisible();
      const launch = page.getByRole("button", { name: "Lancer un module" });
      // Enabled once no other run of the module is queued or running.
      await expect(launch).toBeEnabled({ timeout: 60_000 });
      await launch.click();
      await page.getByRole("menuitem", { name: "Classification ABC/XYZ seule" }).click();
      await expect(page.getByText("Analyse lancée")).toBeVisible();

      // The worker runs it; the page polls every 2 s until the toast and the badge say so.
      const table = page.getByRole("table", { name: "Historique des analyses" });
      const newest = table.getByRole("row").nth(1);
      await expect(newest).toContainText("Classification ABC/XYZ");
      await expect(newest).toContainText("Mariem Sidi");
      await expect(newest.getByText("Terminée")).toBeVisible({ timeout: 90_000 });
      await expect(page.getByText(/^Analyse terminée en/)).toBeVisible();
      await expect(newest).toContainText(/produits? classés?/);

      // The matrix is filled with the run's products: ours has no demand over the last
      // complete months, so it is C (no value) and Z (« aucune demande »).
      await newest.getByRole("button", { name: /^Détails/ }).click();
      await page.getByRole("dialog").getByRole("link", { name: "Voir la classification" }).click();
      await expect(page).toHaveURL(/\/classification$/);
      const matrix = page.getByRole("group", { name: "Matrice ABC/XYZ" });
      const cz = matrix.getByRole("button", { name: /^Classe CZ/ });
      await expect(cz).toHaveAccessibleName(/[1-9]\d* produits?/);
      await expect(page.getByRole("link", { name: /^Mis à jour le / })).toBeVisible();

      await cz.click();
      await expect(page).toHaveURL(/cellule=CZ/);
      await expect(cz).toHaveAttribute("aria-pressed", "true");
      await expect(page.getByRole("heading", { name: /Cellule/ })).toBeVisible();
      const products = page.getByRole("table", { name: "Produits classés" });
      await page.getByRole("searchbox", { name: "Rechercher un nom ou une référence" }).fill(tag);
      const row = products.getByRole("row").filter({ hasText: product.name });
      await expect(row).toBeVisible();
      await expect(row).toContainText("CZ");
      await expect(row).toContainText("Aucune demande");

      // Another cell: the table follows.
      await matrix.getByRole("button", { name: /^Classe AX/ }).click();
      await expect(page).toHaveURL(/cellule=AX/);
      await expect(products.getByRole("row").filter({ hasText: product.name })).toHaveCount(0);
      expect(problems).toEqual([]);
    });
  });

  test.describe("prévisions", () => {
    test.use({ storageState: STORAGE.admin });

    test("lance les prévisions, la vue d'ensemble se remplit et un produit montre son graphique", async ({
      page,
      problems,
    }) => {
      test.setTimeout(240_000);
      // The E2E database holds three products with 26 weeks of sales (create_e2e_history).
      const name = "Thé vert Gunpowder, carton de 24 × 500 g";

      await page.goto("/analyses");
      const launch = page.getByRole("button", { name: "Lancer un module" });
      await expect(launch).toBeEnabled({ timeout: 60_000 });
      await launch.click();
      await page.getByRole("menuitem", { name: "Prévisions seules" }).click();
      await expect(page.getByText("Analyse lancée")).toBeVisible();

      const table = page.getByRole("table", { name: "Historique des analyses" });
      const newest = table.getByRole("row").nth(1);
      await expect(newest).toContainText("Prévisions");
      await expect(newest).toContainText("Mariem Sidi");
      await expect(newest.getByText("Terminée")).toBeVisible({ timeout: 180_000 });
      await expect(newest).toContainText(/[1-9]\d*\s+produits? prévus?/);

      await newest.getByRole("button", { name: /^Détails/ }).click();
      await page.getByRole("dialog").getByRole("link", { name: "Voir les prévisions" }).click();
      await expect(page).toHaveURL(/\/previsions$/);
      await expect(page.getByRole("heading", { level: 1, name: "Prévisions" })).toBeVisible();
      await expect(page.getByRole("link", { name: /^Mises à jour le / })).toBeVisible();
      await expect(page.getByText(/^Référence naïve : /)).toBeVisible();

      const overview = page.getByRole("table", { name: "Prévisions par produit" });
      await page
        .getByRole("searchbox", { name: "Rechercher un nom ou une référence" })
        .fill("E2E-HIST");
      await expect(overview.getByRole("row")).toHaveCount(5); // header + 4 products
      const row = overview.getByRole("row").filter({ hasText: name });
      await expect(row).toContainText("Normale");
      await expect(row).toContainText(/\d+ à \d+/);

      await row.getByRole("link", { name }).click();
      await expect(page).toHaveURL(/\/previsions\/\d+$/);
      await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
      await expect(page.getByRole("img", { name: /^Demande hebdomadaire de / })).toBeVisible();
      // The overview stays mounted (hidden) for the back button: only visible text counts.
      await expect(
        page.getByText("Modèle retenu", { exact: true }).filter({ visible: true }),
      ).toBeVisible();
      await expect(page.getByRole("table")).toContainText("Retenu");
      await expect(page.getByRole("table")).toContainText("Référence naïve");
      await expect(
        page.getByText("Estimation", { exact: true }).filter({ visible: true }),
      ).toBeVisible();
      expect(problems).toEqual([]);
    });
  });

  test.describe("gestionnaire", () => {
    test.use({ storageState: STORAGE.manager });

    test("voit l'historique et la classification, sans pouvoir lancer", async ({
      page,
      problems,
    }) => {
      await page.goto("/analyses");
      await expect(page.getByRole("heading", { level: 1, name: "Analyses" })).toBeVisible();
      await expect(page.getByText(/Vous consultez l'historique/)).toBeVisible();
      await expect(page.getByRole("table", { name: "Historique des analyses" })).toBeVisible();
      await expect(page.getByRole("button", { name: /Lancer/ })).toHaveCount(0);

      // The API refuses it too.
      const baseURL = test.info().project.use.baseURL!;
      const response = await page.request.post("/api/backend/analytics/runs", {
        data: { module: "ABC_XYZ" },
        headers: { Origin: new URL(baseURL).origin },
      });
      expect(response.status()).toBe(403);

      await page
        .getByRole("navigation")
        .getByRole("link", { name: /Classification/ })
        .click();
      await expect(
        page.getByRole("heading", { level: 1, name: "Classification ABC/XYZ" }),
      ).toBeVisible();
      await expect(page.getByRole("group", { name: "Matrice ABC/XYZ" })).toBeVisible();
      expect(problems).toEqual([]);
    });
  });
});
