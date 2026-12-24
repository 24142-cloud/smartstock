import type { Page } from "@playwright/test";

import { apiCreate, createCatalog, expect, STORAGE, test, uniqueTag } from "./fixtures";

/**
 * 1280×720 light screenshots of every page of this phase, to check nothing is broken
 * (overflow, cut-off content). Run on demand: `SCREENSHOTS=1 npm run test:e2e -- screenshots`.
 */
test.skip(!process.env.SCREENSHOTS, "screenshots on demand only (SCREENSHOTS=1)");
test.use({ viewport: { width: 1280, height: 720 }, colorScheme: "light", reducedMotion: "reduce" });

const OUT = "test-results/screenshots";

async function noHorizontalOverflow(page: Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(overflow).toBeLessThanOrEqual(0);
}

test("connexion", async ({ page }) => {
  await page.goto("/connexion");
  await noHorizontalOverflow(page);
  await page.screenshot({ path: `${OUT}/connexion.png` });
});

test.describe("administrateur", () => {
  test.use({ storageState: STORAGE.admin });

  for (const [name, path] of [
    ["utilisateurs", "/utilisateurs"],
    ["utilisateurs-nouveau", "/utilisateurs/nouveau"],
    ["compte", "/compte"],
  ] as const) {
    test(name, async ({ page }) => {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await page.waitForLoadState("networkidle");
      await noHorizontalOverflow(page);
      await page.screenshot({ path: `${OUT}/${name}.png` });
    });
  }

  test("catalogue", async ({ page }) => {
    const { category, supplier, product } = await createCatalog(
      page.request,
      test.info().project.use.baseURL!,
      uniqueTag(),
    );
    const shots: [string, string][] = [
      ["produits", "/produits"],
      ["produits-filtres", `/produits?categorie=${category.id}&etat=out`],
      ["produits-nouveau", "/produits/nouveau"],
      ["produit", `/produits/${product.id}`],
      ["produit-modifier", `/produits/${product.id}/modifier`],
      ["categories", "/categories"],
      ["fournisseurs", "/fournisseurs"],
      ["fournisseurs-nouveau", "/fournisseurs/nouveau"],
      ["fournisseur", `/fournisseurs/${supplier.id}`],
    ];
    for (const [name, path] of shots) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await page.waitForLoadState("networkidle");
      await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
      await noHorizontalOverflow(page);
      await page.screenshot({ path: `${OUT}/${name}.png` });
    }

    await page.goto(`/categories?q=${encodeURIComponent(category.name)}`);
    await page.getByRole("button", { name: category.name, exact: true }).click();
    await expect(page.getByRole("dialog")).toContainText(product.name);
    await page.screenshot({ path: `${OUT}/categorie-produits.png` });
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Nouvelle catégorie" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Créer la catégorie" }).click();
    await expect(page.getByText("Saisissez le nom de la catégorie.")).toBeVisible();
    await page.screenshot({ path: `${OUT}/categorie-dialogue.png` });
  });

  test("mouvements et alertes", async ({ page }) => {
    const baseURL = test.info().project.use.baseURL!;
    const { product } = await createCatalog(page.request, baseURL, uniqueTag());
    const origin = { Origin: new URL(baseURL).origin };
    for (const data of [
      { movement_type: "IN", quantity: 60 },
      { movement_type: "OUT", reason: "SALE", quantity: 22 },
      { movement_type: "OUT", reason: "SALE", quantity: 25 },
    ]) {
      const response = await page.request.post("/api/backend/movements", {
        data: { product: product.id, ...data },
        headers: origin,
      });
      expect(response.status()).toBe(201);
    }
    const shots: [string, string][] = [
      ["mouvements", "/mouvements"],
      ["alertes", "/alertes"],
      ["alertes-historique", "/alertes?vue=historique"],
      ["produit-stock", `/produits/${product.id}`],
      ["produit-mouvements", `/produits/${product.id}?onglet=mouvements`],
    ];
    for (const [name, path] of shots) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await page.waitForLoadState("networkidle");
      await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
      await noHorizontalOverflow(page);
      await page.screenshot({ path: `${OUT}/${name}.png` });
    }

    await page.goto(`/produits/${product.id}`);
    await page.getByRole("button", { name: "Enregistrer une sortie" }).click();
    const sheet = page.getByRole("dialog", { name: "Nouveau mouvement de stock" });
    await sheet.getByLabel(/^Quantité/).fill("20");
    await sheet.getByRole("button", { name: "Enregistrer la sortie" }).click();
    await expect(sheet.getByText("Stock insuffisant : 13 unités disponibles.")).toBeVisible();
    await page.screenshot({ path: `${OUT}/mouvement-panneau.png` });
    await page.keyboard.press("Escape");

    await page.getByRole("button", { name: /^Notifications/ }).click();
    await expect(page.getByText("Voir toutes les alertes")).toBeVisible();
    await page.screenshot({ path: `${OUT}/notifications.png` });
  });

  test("commandes", async ({ page }) => {
    const baseURL = test.info().project.use.baseURL!;
    const tag = uniqueTag();
    const { category, supplier, product } = await createCatalog(page.request, baseURL, tag);
    const juice = await apiCreate(page.request, baseURL, "products", {
      name: `Jus d'orange 1 L ${tag}`,
      reference: `JUS-${tag}`,
      category: category.id,
      supplier: supplier.id,
      unit_price: "95.50",
      min_threshold: 10,
    });
    const partial = await apiCreate(page.request, baseURL, "purchase-orders", {
      supplier: supplier.id,
      notes: "Livraison au dépôt de Tevragh Zeina, avant 12:00.",
      lines: [
        { product: product.id, quantity: 120 },
        { product: juice.id, quantity: 48, unit_cost: "92.00" },
      ],
    });
    const lines = partial.lines as { id: number }[];
    const received = await page.request.post(`/api/backend/purchase-orders/${partial.id}/receive`, {
      data: {
        lines: [
          { line: lines[0]!.id, quantity: 80 },
          { line: lines[1]!.id, quantity: 0 },
        ],
      },
      headers: { Origin: new URL(baseURL).origin },
    });
    expect(received.status()).toBe(200);
    await apiCreate(page.request, baseURL, "purchase-orders", {
      supplier: supplier.id,
      lines: [{ product: juice.id, quantity: 36 }],
    });

    const shots: [string, string][] = [
      ["commandes", `/commandes?fournisseur=${supplier.id}`],
      ["commandes-nouveau", `/commandes/nouveau?produit=${product.id}`],
      ["commande", `/commandes/${partial.id}`],
      ["fournisseur-historique", `/fournisseurs/${supplier.id}`],
    ];
    for (const [name, path] of shots) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await page.waitForLoadState("networkidle");
      await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
      await noHorizontalOverflow(page);
      await page.screenshot({ path: `${OUT}/${name}.png` });
    }
    await page.screenshot({ path: `${OUT}/fournisseur-historique-page.png`, fullPage: true });

    await page.goto(`/commandes/${partial.id}`);
    await page.getByRole("button", { name: "Réceptionner" }).click();
    await expect(page.getByRole("dialog", { name: /^Réceptionner/ })).toBeVisible();
    await page.screenshot({ path: `${OUT}/commande-reception.png` });
  });

  test("utilisateurs-modifier", async ({ page }) => {
    await page.goto("/utilisateurs");
    await page
      .getByRole("row")
      .filter({ hasText: "gestionnaire@smartstock.mr" })
      .getByRole("button")
      .click();
    await page.getByRole("menuitem", { name: "Modifier" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Ahmed Vall" })).toBeVisible();
    await noHorizontalOverflow(page);
    await page.screenshot({ path: `${OUT}/utilisateurs-modifier.png` });
  });

  test("dialogue-mot-de-passe", async ({ page }) => {
    await page.goto("/utilisateurs");
    await page
      .getByRole("row")
      .filter({ hasText: "gestionnaire@smartstock.mr" })
      .getByRole("button")
      .click();
    await page.getByRole("menuitem", { name: "Définir le mot de passe" }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.screenshot({ path: `${OUT}/utilisateurs-mot-de-passe.png` });
  });

  test("404", async ({ page }) => {
    // Signed out, proxy.ts sends every unknown path to /connexion first.
    await page.goto("/introuvable");
    await expect(page.getByRole("heading", { name: "Page introuvable" })).toBeVisible();
    await noHorizontalOverflow(page);
    await page.screenshot({ path: `${OUT}/404.png` });
  });

  test("500", async ({ page }) => {
    // The edit page cannot load its user: the API answers 500.
    await page.route("**/api/backend/users/*", (route) =>
      route.fulfill({ status: 500, json: { type: "server_error", detail: "Erreur", errors: {} } }),
    );
    await page.goto("/utilisateurs/2/modifier");
    await expect(page.getByText("Impossible de charger les données")).toBeVisible();
    await page.screenshot({ path: `${OUT}/erreur-chargement.png` });
  });
});

test.describe("gestionnaire", () => {
  test.use({ storageState: STORAGE.manager });

  test("produits-gestionnaire", async ({ page }) => {
    await page.goto("/produits");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.waitForLoadState("networkidle");
    await noHorizontalOverflow(page);
    await page.screenshot({ path: `${OUT}/produits-gestionnaire.png` });
  });

  test("compte-gestionnaire", async ({ page }) => {
    await page.goto("/compte");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await noHorizontalOverflow(page);
    await page.screenshot({ path: `${OUT}/compte-gestionnaire.png` });
  });
});
