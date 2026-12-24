import {
  apiCreate,
  createCatalog,
  expect,
  expectAccessible,
  STORAGE,
  test,
  uniqueTag,
} from "./fixtures";

test.describe("administrateur", () => {
  test.use({ storageState: STORAGE.admin });

  test("passer sous le seuil ouvre une alerte « Stock faible » (cloche et /alertes)", async ({
    page,
    problems,
  }) => {
    const baseURL = test.info().project.use.baseURL!;
    const tag = uniqueTag();
    // Seuil minimal 20; a new product is out of stock, an entry of 25 resolves that.
    const { product } = await createCatalog(page.request, baseURL, tag);
    await apiCreate(page.request, baseURL, "movements", {
      product: product.id,
      movement_type: "IN",
      quantity: 25,
    });

    // The exit that crosses the threshold: 25 → 18.
    await page.goto(`/produits/${product.id}`);
    await page.getByRole("button", { name: "Enregistrer une sortie" }).click();
    const sheet = page.getByRole("dialog", { name: "Nouveau mouvement de stock" });
    await sheet.getByLabel(/^Quantité/).fill("7");
    await expect(sheet.getByText("Stock après opération : 18")).toBeVisible();
    await sheet.getByRole("combobox", { name: /^Motif/ }).click();
    await page.getByRole("option", { name: "Vente" }).click();
    await sheet.getByRole("button", { name: "Enregistrer la sortie" }).click();
    await expect(page.getByText("Sortie enregistrée : 7 unités. Stock restant 18.")).toBeVisible();
    await expect(page.getByText("Stock faible").first()).toBeVisible();

    // The bell lists it (the mutation refreshes the summary at once).
    await page.getByRole("button", { name: /^Notifications/ }).click();
    const popover = page.getByRole("dialog").filter({ hasText: "Voir toutes les alertes" });
    await expect(
      popover.getByRole("link", { name: new RegExp(`Eau minérale 1,5 L ${tag}`) }),
    ).toBeVisible();
    await popover.getByRole("link", { name: "Voir toutes les alertes" }).click();

    // /alertes: open, linked to its product; the stock-out alert is in the history.
    await expect(page).toHaveURL(/\/alertes$/);
    await page.getByRole("searchbox").fill(tag);
    const row = page.getByRole("row").filter({ hasText: `Eau minérale 1,5 L ${tag}` });
    await expect(row).toContainText("Stock faible");
    await expect(row).toContainText("seuil 20");
    await expect(row.getByRole("link", { name: `Eau minérale 1,5 L ${tag}` })).toHaveAttribute(
      "href",
      `/produits/${product.id}`,
    );

    await page.getByRole("tab", { name: "Historique" }).click();
    await expect(page).toHaveURL(/vue=historique/);
    const resolved = page.getByRole("row").filter({ hasText: `Eau minérale 1,5 L ${tag}` });
    await expect(resolved).toContainText("Rupture de stock");
    await expect(resolved).toContainText("automatiquement, par une entrée de stock");
    expect(problems).toEqual([]);
  });

  test("le gestionnaire voit aussi les alertes ouvertes", async ({ browser }) => {
    const baseURL = test.info().project.use.baseURL!;
    const manager = await browser.newContext({ storageState: STORAGE.manager, baseURL });
    const page = await manager.newPage();
    await page.goto("/alertes");
    await expect(page.getByRole("heading", { level: 1, name: "Alertes" })).toBeVisible();
    await expect(page.getByRole("tab", { name: /^Ouvertes/ })).toBeVisible();
    await manager.close();
  });

  for (const theme of ["light", "dark"] as const) {
    test(`accessibilité de /alertes (${theme})`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: theme });
      await createCatalog(page.request, test.info().project.use.baseURL!, uniqueTag());
      for (const path of ["/alertes", "/alertes?vue=historique"]) {
        await page.goto(path);
        await expect(page.getByRole("heading", { level: 1, name: "Alertes" })).toBeVisible();
        await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
        await expectAccessible(page);
      }
      await page.getByRole("button", { name: /^Notifications/ }).click();
      await expect(page.getByText("Voir toutes les alertes")).toBeVisible();
      await expectAccessible(page, "[data-slot=popover-content]");
    });
  }
});
