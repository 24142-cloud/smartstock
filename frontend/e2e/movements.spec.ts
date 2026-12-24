import { readFile } from "node:fs/promises";

import type { Page } from "@playwright/test";

import {
  apiCreate,
  createCatalog,
  expect,
  expectAccessible,
  STORAGE,
  test,
  uniqueTag,
  type Created,
} from "./fixtures";

/** The « Nouveau mouvement de stock » sheet. */
function sheet(page: Page) {
  return page.getByRole("dialog", { name: "Nouveau mouvement de stock" });
}

/** Opens the sheet from the product page's quick action. */
async function openFromProduct(page: Page, product: Created, action: string) {
  await page.goto(`/produits/${product.id}`);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(product.name);
  await page.getByRole("button", { name: action }).click();
  await expect(sheet(page)).toBeVisible();
  await expect(sheet(page).getByText(/^Disponible :/)).toBeVisible();
}

test.describe("administrateur", () => {
  test.use({ storageState: STORAGE.admin });

  test("une entrée augmente le stock, une sortie trop grande est refusée", async ({
    page,
    problems,
  }) => {
    const { product } = await createCatalog(
      page.request,
      test.info().project.use.baseURL!,
      uniqueTag(),
    );

    // Entrée de 30: the supplier is the product's, the stock goes from 0 to 30.
    await openFromProduct(page, product, "Enregistrer une entrée");
    await expect(sheet(page).getByText("Disponible : 0")).toBeVisible();
    await sheet(page)
      .getByLabel(/^Quantité/)
      .fill("30");
    await expect(sheet(page).getByText("Stock après opération : 30")).toBeVisible();
    await sheet(page).getByRole("button", { name: "Enregistrer l'entrée" }).click();
    await expect(page.getByText("Entrée enregistrée : 30 unités. Stock : 30.")).toBeVisible();
    await expect(sheet(page)).toBeHidden();
    await expect(page.getByText("30 unités", { exact: true }).first()).toBeVisible();

    // A sortie above the stock: blocked in the form, with the available quantity.
    await page.getByRole("button", { name: "Enregistrer une sortie" }).click();
    await expect(sheet(page).getByText("Disponible : 30")).toBeVisible();
    await sheet(page)
      .getByLabel(/^Quantité/)
      .fill("45");
    await sheet(page)
      .getByRole("combobox", { name: /^Motif/ })
      .click();
    await page.getByRole("option", { name: "Vente" }).click();
    await sheet(page).getByRole("button", { name: "Enregistrer la sortie" }).click();
    await expect(sheet(page).getByText("Stock insuffisant : 30 unités disponibles.")).toBeVisible();
    await page.keyboard.press("Escape");

    // The API refuses it too (409), with the same clear message.
    const response = await page.request.post("/api/backend/movements", {
      data: { product: product.id, movement_type: "OUT", reason: "SALE", quantity: 45 },
      headers: { Origin: new URL(test.info().project.use.baseURL!).origin },
    });
    expect(response.status()).toBe(409);
    expect((await response.json()).detail).toBe(
      "Stock insuffisant : 30 unités disponibles, 45 demandées.",
    );

    // The Mouvements tab lists the entry.
    await page.getByRole("tab", { name: "Mouvements" }).click();
    await expect(page).toHaveURL(/onglet=mouvements/);
    await expect(page.getByRole("row").filter({ hasText: "Entrée" })).toContainText("+30");
    expect(problems).toEqual([]);
  });

  test("un ajustement sans commentaire est refusé", async ({ page, problems }) => {
    const { product } = await createCatalog(
      page.request,
      test.info().project.use.baseURL!,
      uniqueTag(),
    );
    await page.goto(`/produits/${product.id}`);
    await page.getByRole("button", { name: "Plus d'actions sur le produit" }).click();
    await page.getByRole("menuitem", { name: "Enregistrer un ajustement" }).click();

    await sheet(page)
      .getByLabel(/^Écart/)
      .fill("12");
    await sheet(page).getByRole("button", { name: "Enregistrer l'ajustement" }).click();
    await expect(sheet(page).getByText("Expliquez la raison de l'ajustement.")).toBeVisible();

    await sheet(page)
      .getByLabel(/^Commentaire/)
      .fill("Inventaire du 24/12 : 12 packs trouvés");
    await sheet(page).getByRole("button", { name: "Enregistrer l'ajustement" }).click();
    const confirm = page.getByRole("alertdialog", { name: "Confirmer l'ajustement" });
    await expect(confirm).toContainText("passera de 0 à 12");
    await confirm.getByRole("button", { name: "Enregistrer l'ajustement" }).click();
    await expect(page.getByText(/Ajustement enregistré/)).toBeVisible();

    // Without a comment the API refuses it as well (400 on the field).
    const response = await page.request.post("/api/backend/movements", {
      data: { product: product.id, movement_type: "ADJUSTMENT", quantity: -2 },
      headers: { Origin: new URL(test.info().project.use.baseURL!).origin },
    });
    expect(response.status()).toBe(400);
    expect((await response.json()).errors.comment).toBeDefined();
    expect(problems).toEqual([]);
  });

  test("l'historique filtre par type et produit, et s'exporte", async ({ page, problems }) => {
    const baseURL = test.info().project.use.baseURL!;
    const tag = uniqueTag();
    const { product } = await createCatalog(page.request, baseURL, tag);
    await apiCreate(page.request, baseURL, "movements", {
      product: product.id,
      movement_type: "IN",
      quantity: 50,
    });
    await apiCreate(page.request, baseURL, "movements", {
      product: product.id,
      movement_type: "OUT",
      reason: "SALE",
      quantity: 8,
    });

    await page.goto(`/mouvements?produit=${product.id}&type=OUT`);
    await expect(page.getByRole("heading", { level: 1, name: "Mouvements" })).toBeVisible();
    const rows = page.getByRole("table").getByRole("row");
    await expect(rows).toHaveCount(2);
    await expect(rows.nth(1)).toContainText("Vente");
    await expect(rows.nth(1)).toContainText("−8");

    const download = page.waitForEvent("download");
    await page.getByRole("button", { name: "Exporter" }).click();
    const csv = await readFile((await (await download).path())!, "utf8");
    const lines = csv.trim().split("\r\n");
    expect(lines).toHaveLength(2);
    expect(lines[1]).toContain(`;Sortie;Vente;BOI-${tag};Eau minérale 1,5 L ${tag};-8;42;`);
    expect(problems).toEqual([]);
  });
});

test.describe("gestionnaire", () => {
  test.use({ storageState: STORAGE.manager });

  test("le gestionnaire enregistre une entrée et une sortie depuis l'en-tête", async ({
    page,
    browser,
    problems,
  }) => {
    const baseURL = test.info().project.use.baseURL!;
    const admin = await browser.newContext({ storageState: STORAGE.admin, baseURL });
    const { product } = await createCatalog(admin.request, baseURL, uniqueTag());
    await admin.close();

    await page.goto("/mouvements");
    await page.getByRole("banner").getByRole("button", { name: "Nouveau mouvement" }).click();
    // It opens on « Sortie », the most frequent operation.
    await expect(sheet(page).getByRole("radio", { name: "Sortie" })).toBeChecked();
    await sheet(page).getByRole("radio", { name: "Entrée" }).click();
    await sheet(page)
      .getByRole("combobox", { name: /^Produit/ })
      .click();
    await page.getByPlaceholder("Nom ou référence…").fill(product.name as string);
    await page.getByRole("option", { name: new RegExp(product.name as string) }).click();
    await sheet(page)
      .getByLabel(/^Quantité/)
      .fill("24");
    await sheet(page).getByRole("button", { name: "Enregistrer l'entrée" }).click();
    await expect(page.getByText("Entrée enregistrée : 24 unités. Stock : 24.")).toBeVisible();

    await openFromProduct(page, product, "Enregistrer une sortie");
    await sheet(page)
      .getByLabel(/^Quantité/)
      .fill("4");
    await sheet(page)
      .getByRole("combobox", { name: /^Motif/ })
      .click();
    await page.getByRole("option", { name: "Usage interne" }).click();
    await sheet(page).getByRole("button", { name: "Enregistrer la sortie" }).click();
    await expect(page.getByText("Sortie enregistrée : 4 unités. Stock restant 20.")).toBeVisible();

    await page.goto(`/mouvements?produit=${product.id}`);
    await expect(page.getByRole("table").getByRole("row")).toHaveCount(3);
    await expect(page.getByRole("table")).toContainText(/Ahmed Vall/);
    expect(problems).toEqual([]);
  });
});

test.describe("accessibilité", () => {
  test.use({ storageState: STORAGE.admin });

  for (const theme of ["light", "dark"] as const) {
    test(`mouvements, panneau et fiche produit (${theme})`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: theme });
      const { product } = await createCatalog(
        page.request,
        test.info().project.use.baseURL!,
        uniqueTag(),
      );
      await page.goto("/mouvements");
      await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
      await expectAccessible(page);

      await openFromProduct(page, product, "Enregistrer une sortie");
      await expectAccessible(page, "[role=dialog]");
      await page.keyboard.press("Escape");

      await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
      await expectAccessible(page);
      await page.getByRole("tab", { name: "Mouvements" }).click();
      await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
      await expectAccessible(page);
    });
  }
});
