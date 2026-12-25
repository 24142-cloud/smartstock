import {
  apiCreate,
  createBurstAnomaly,
  createCatalog,
  ensureClassification,
  ensureForecasts,
  ensureReplenishment,
  expect,
  expectAccessible,
  forecastProductId,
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
          [`/produits/${product.id}?onglet=mouvements`, product.name],
          [`/produits/${product.id}?onglet=commandes`, product.name],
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
        await expectAccessible(page, "[role=dialog]");
        await page.keyboard.press("Escape");
        await page.getByRole("button", { name: "Nouvelle catégorie" }).click();
        await expect(page.getByRole("dialog")).toBeVisible();
        await expectAccessible(page, "[role=dialog]");
      });

      test("commandes : liste, formulaire, fiche et réception", async ({ page }) => {
        test.setTimeout(90_000);
        const baseURL = test.info().project.use.baseURL!;
        const { supplier, product } = await createCatalog(page.request, baseURL, uniqueTag());
        const order = await apiCreate(page.request, baseURL, "purchase-orders", {
          supplier: supplier.id,
          lines: [{ product: product.id, quantity: 24 }],
        });
        const pages: [string, string][] = [
          [`/commandes?fournisseur=${supplier.id}`, "Commandes"],
          [`/commandes/nouveau?produit=${product.id}`, "Nouvelle commande"],
          [`/commandes/${order.id}`, order.number as string],
          [`/commandes/${order.id}/modifier`, `Modifier ${order.number as string}`],
          [`/fournisseurs/${supplier.id}`, supplier.name],
        ];
        for (const [path, title] of pages) {
          await page.goto(path);
          await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
          await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
          await expectAccessible(page);
        }

        await page.goto(`/commandes/${order.id}`);
        await page.getByRole("button", { name: "Réceptionner" }).click();
        await expect(page.getByRole("dialog", { name: /^Réceptionner/ })).toBeVisible();
        await expectAccessible(page, "[role=dialog]");
        await page.keyboard.press("Escape");
        await page.getByRole("button", { name: "Annuler la commande" }).click();
        await expect(page.getByRole("alertdialog")).toBeVisible();
        await expectAccessible(page, "[role=alertdialog]");
      });

      test("/rapports, avec un aperçu ouvert", async ({ page }) => {
        // A movement of the last 30 days, so the preview holds a table (CI starts empty).
        const baseURL = test.info().project.use.baseURL!;
        const { product } = await createCatalog(page.request, baseURL, uniqueTag());
        await apiCreate(page.request, baseURL, "movements", {
          product: product.id,
          movement_type: "IN",
          quantity: 30,
        });
        await page.goto("/rapports");
        await expect(page.getByRole("heading", { level: 1, name: "Rapports" })).toBeVisible();
        const card = page.getByRole("region", { name: "Historique des mouvements" });
        await card.getByRole("button", { name: "Aperçu" }).click();
        await expect(card.getByRole("table", { name: "Mouvements" })).toBeVisible();
        await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
        await expectAccessible(page);
      });

      test("/journal et une entrée", async ({ page }) => {
        await page.goto("/journal");
        await expect(page.getByRole("heading", { level: 1, name: "Journal" })).toBeVisible();
        await expect(page.getByRole("row").nth(1)).toBeVisible();
        await expectAccessible(page);
        // A short window, so the sheet scrolls: its body must be reachable by keyboard.
        await page.setViewportSize({ width: 1280, height: 420 });
        await page
          .getByRole("button", { name: /^Détails : / })
          .first()
          .click();
        await expect(page.getByRole("dialog").getByText("Changements")).toBeVisible();
        await expectAccessible(page, "[role=dialog]");
      });

      test("/classification, avec une cellule choisie", async ({ page }) => {
        test.setTimeout(120_000);
        await ensureClassification(page.request, test.info().project.use.baseURL!);
        await page.goto("/classification?cellule=CZ");
        await expect(page.getByRole("heading", { name: /Cellule/ })).toBeVisible();
        await expect(page.getByRole("table", { name: "Produits classés" })).toBeVisible();
        await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
        await expectAccessible(page);
      });

      test("/previsions et la prévision d'un produit", async ({ page }) => {
        test.setTimeout(180_000);
        await ensureForecasts(page.request, test.info().project.use.baseURL!);
        await page.goto("/previsions");
        await expect(page.getByRole("heading", { level: 1, name: "Prévisions" })).toBeVisible();
        await expect(page.getByRole("table", { name: "Prévisions par produit" })).toBeVisible();
        await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
        await expectAccessible(page);

        const id = await forecastProductId(page.request);
        for (const path of [`/previsions/${id}`, `/produits/${id}?onglet=previsions`]) {
          await page.goto(path);
          await expect(page.getByText("Modèles comparés")).toBeVisible();
          await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
          await expectAccessible(page);
        }
      });

      test("/reapprovisionnement, le détail d'une recommandation et l'onglet du produit", async ({
        page,
      }) => {
        test.setTimeout(240_000);
        await ensureReplenishment(page.request, test.info().project.use.baseURL!);
        await page.goto("/reapprovisionnement");
        await expect(
          page.getByRole("heading", { level: 1, name: "Réapprovisionnement" }),
        ).toBeVisible();
        const table = page.getByRole("table", { name: "Recommandations de réapprovisionnement" });
        await expect(table.locator("tbody tr").first()).toBeVisible();
        await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
        await expectAccessible(page);

        await table.locator("tbody tr").first().getByRole("button").first().click();
        const sheet = page.getByRole("dialog");
        await expect(sheet.getByText(/^Simulation sur \d+ mois$/)).toBeVisible();
        await expectAccessible(page, "[role=dialog]");
        await sheet.getByRole("link", { name: "Fiche produit" }).click();
        await expect(page).toHaveURL(/onglet=reapprovisionnement/);
        await expect(page.getByText(/^Simulation sur \d+ mois$/)).toBeVisible();
        await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
        await expectAccessible(page);
      });

      test("/analyses et une exécution", async ({ page }) => {
        test.setTimeout(120_000);
        await ensureClassification(page.request, test.info().project.use.baseURL!);
        await page.goto("/analyses");
        await expect(page.getByRole("heading", { level: 1, name: "Analyses" })).toBeVisible();
        await expect(page.getByRole("row").nth(1)).toBeVisible();
        await expectAccessible(page);
        await page
          .getByRole("button", { name: /^Détails : / })
          .first()
          .click();
        await expect(page.getByRole("dialog").getByText("Lancée par")).toBeVisible();
        await expectAccessible(page, "[role=dialog]");
      });

      test("/anomalies, une anomalie et l'onglet du produit", async ({ page }) => {
        test.setTimeout(240_000);
        const { product, anomalyId } = await createBurstAnomaly(
          page.request,
          test.info().project.use.baseURL!,
        );
        await page.goto("/anomalies");
        await expect(page.getByRole("heading", { level: 1, name: "Anomalies" })).toBeVisible();
        await expect(page.getByRole("row").nth(1)).toBeVisible();
        await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
        await expectAccessible(page);
        await page.goto(`/anomalies/${anomalyId}`);
        await expect(
          page.getByRole("heading", { level: 1, name: "Rafale de mouvements" }),
        ).toBeVisible();
        await expect(page.getByRole("img", { name: /mouvements du produit/ })).toBeVisible();
        await expectAccessible(page);
        await page.goto(`/produits/${product.id}?onglet=anomalies`);
        await expect(page.getByRole("table", { name: "Anomalies du produit" })).toBeVisible();
        await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
        await expectAccessible(page);
      });

      test("/parametres", async ({ page }) => {
        await page.goto("/parametres");
        await expect(page.getByRole("heading", { level: 1, name: "Paramètres" })).toBeVisible();
        await expect(page.getByLabel("Seuil de la classe A")).toBeVisible();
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
