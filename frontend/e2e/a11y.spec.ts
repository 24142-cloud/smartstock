import { expect, expectAccessible, STORAGE, test } from "./fixtures";

for (const theme of ["light", "dark"] as const) {
  test.describe(`accessibilité (${theme === "light" ? "clair" : "sombre"})`, () => {
    test.use({ colorScheme: theme });

    test("/connexion", async ({ page }) => {
      await page.goto("/connexion");
      await expect(page.getByRole("heading", { name: "Connexion" })).toBeVisible();
      await expectAccessible(page);
    });

    test.describe("administrateur", () => {
      test.use({ storageState: STORAGE.admin });

      test("/compte", async ({ page }) => {
        await page.goto("/compte");
        await expect(page.getByRole("heading", { level: 1, name: "Mon compte" })).toBeVisible();
        await expectAccessible(page);
      });

      test("/utilisateurs", async ({ page }) => {
        await page.goto("/utilisateurs");
        await expect(page.getByRole("row").nth(1)).toBeVisible();
        await expectAccessible(page);
      });

      test("/utilisateurs/nouveau", async ({ page }) => {
        await page.goto("/utilisateurs/nouveau");
        await expect(
          page.getByRole("heading", { level: 1, name: "Nouvel utilisateur" }),
        ).toBeVisible();
        await expectAccessible(page);
      });

      test("page 404", async ({ page }) => {
        const response = await page.goto("/cette-page-n-existe-pas");
        expect(response?.status()).toBe(404);
        await expect(page.getByRole("heading", { name: "Page introuvable" })).toBeVisible();
        await expectAccessible(page);
      });
    });
  });
}
