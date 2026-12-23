import {
  createCatalog,
  expect,
  expectAccessible,
  settled,
  STORAGE,
  test,
  uniqueTag,
} from "./fixtures";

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

      test("catalogue : listes, fiches et formulaires", async ({ page }) => {
        test.setTimeout(90_000);
        const { category, supplier, product } = await createCatalog(
          page.request,
          test.info().project.use.baseURL!,
          uniqueTag(),
        );
        const pages: [string, string][] = [
          [`/produits?categorie=${category.id}`, "Produits"],
          ["/produits/nouveau", "Nouveau produit"],
          [`/produits/${product.id}`, product.name],
          [`/produits/${product.id}/modifier`, `Modifier ${product.name}`],
          ["/categories", "Catégories"],
          ["/fournisseurs", "Fournisseurs"],
          ["/fournisseurs/nouveau", "Nouveau fournisseur"],
          [`/fournisseurs/${supplier.id}`, supplier.name],
        ];
        for (const [path, title] of pages) {
          await page.goto(path);
          await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
          await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
          await expectAccessible(page);
        }

        // The category dialog and its products sheet.
        await page.goto(`/categories?q=${encodeURIComponent(category.name)}`);
        await page.getByRole("button", { name: category.name, exact: true }).click();
        await expect(page.getByRole("dialog")).toContainText(product.name);
        await settled(page.getByRole("dialog"));
        await expectAccessible(page, "[role=dialog]");
        await page.keyboard.press("Escape");
        await page.getByRole("button", { name: "Nouvelle catégorie" }).click();
        await expect(page.getByRole("dialog")).toBeVisible();
        await settled(page.getByRole("dialog"));
        await expectAccessible(page, "[role=dialog]");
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
