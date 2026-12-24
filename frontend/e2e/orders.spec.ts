import type { APIRequestContext, Page } from "@playwright/test";

import {
  apiCreate,
  createCatalog,
  expect,
  STORAGE,
  test,
  uniqueTag,
  type Created,
} from "./fixtures";

/** A supplier with two products: water (180 MRU) and juice (95,50 MRU). */
async function twoProducts(request: APIRequestContext, baseURL: string) {
  const tag = uniqueTag();
  const { category, supplier, product: water } = await createCatalog(request, baseURL, tag);
  const juice = await apiCreate(request, baseURL, "products", {
    name: `Jus d'orange 1 L ${tag}`,
    reference: `JUS-${tag}`,
    category: category.id,
    supplier: supplier.id,
    unit_price: "95.50",
    min_threshold: 10,
  });
  return { supplier, water, juice };
}

async function pickIn(page: Page, field: RegExp | string, search: string, option: string) {
  await page.getByRole("combobox", { name: field }).click();
  await page.getByRole("dialog").last().getByRole("combobox").fill(search);
  // Picked with the keyboard: the search leaves one match, highlighted. Other tests add
  // products meanwhile, and a refreshed list moves its nodes under a pointer click.
  await expect(page.getByRole("option", { name: new RegExp(escape(option)) })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await page.keyboard.press("Enter");
}

const escape = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Fills the new order form: the supplier, then one line per product. */
async function fillOrder(page: Page, supplier: Created, lines: [Created, string][]) {
  await page.goto("/commandes/nouveau");
  await expect(page.getByRole("heading", { level: 1, name: "Nouvelle commande" })).toBeVisible();
  await pickIn(page, /^Fournisseur/, supplier.name, supplier.name);
  for (const [index, [product, quantity]] of lines.entries()) {
    if (index > 0) await page.getByRole("button", { name: "Ajouter une ligne" }).click();
    const position = index + 1;
    await pickIn(page, `Produit, ligne ${position}`, product.reference as string, product.name);
    await page.getByLabel(`Quantité, ligne ${position}`).fill(quantity);
  }
}

/** The order page's status badge, in its header. */
function status(page: Page, label: string) {
  return page.getByRole("main").locator("header").getByText(label, { exact: true });
}

function receptionSheet(page: Page) {
  return page.getByRole("dialog", { name: /^Réceptionner CMD-/ });
}

test.describe("administrateur", () => {
  test.use({ storageState: STORAGE.admin });

  test("une commande à deux lignes, reçue en deux fois", async ({ page, problems }) => {
    const { supplier, water, juice } = await twoProducts(
      page.request,
      test.info().project.use.baseURL!,
    );

    await fillOrder(page, supplier, [
      [water, "40"],
      [juice, "30"],
    ]);
    // The unit cost comes from the product price; the totals follow.
    await expect(page.getByLabel("Coût unitaire, ligne 1")).toHaveValue("180,00");
    await expect(page.getByLabel("Coût unitaire, ligne 2")).toHaveValue("95,50");
    await expect(page.getByTestId("order-total")).toHaveText(/10\s065,00\sMRU/);
    await page.getByRole("button", { name: "Créer la commande" }).click();

    // The first visit to an order page waits for the server: give it time.
    await expect(page).toHaveURL(/\/commandes\/\d+$/, { timeout: 15_000 });
    const heading = page.getByRole("heading", { level: 1 });
    await expect(heading).toHaveText(/^CMD-\d{4}-\d{4,}$/);
    const number = (await heading.textContent())!;
    await expect(status(page, "En attente")).toBeVisible();
    await expect(page.getByRole("link", { name: "Modifier" })).toBeVisible();

    // Partial reception: 25 bottles of water, no juice yet.
    await page.getByRole("button", { name: "Réceptionner" }).click();
    const sheet = receptionSheet(page);
    await expect(sheet.getByLabel(`Quantité reçue, ${water.name}`)).toHaveValue("40");
    await sheet.getByLabel(`Quantité reçue, ${water.name}`).fill("25");
    await sheet.getByLabel(`Quantité reçue, ${juice.name}`).fill("0");
    await sheet.getByRole("button", { name: "Enregistrer la réception" }).click();
    await expect(page.getByText("Réception enregistrée : 25 unités.")).toBeVisible();
    await expect(sheet).toBeHidden();
    await expect(status(page, "Partiellement reçue")).toBeVisible();
    // Lines no longer change after a reception.
    await expect(page.getByRole("link", { name: "Modifier" })).toBeHidden();
    await expect(page.getByRole("region", { name: "Réceptions" })).toContainText("+25");

    // The stock went up; the rest is « en commande » on the product.
    await page.goto(`/produits/${water.id}`);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(water.name);
    await expect(page.getByText("25 unités", { exact: true }).first()).toBeVisible();
    await expect(page.getByRole("link", { name: "15 unités" })).toBeVisible();
    // Its « Commandes » tab lists the order, still partially received.
    await page.getByRole("tab", { name: "Commandes" }).click();
    const productOrders = page.getByRole("table", { name: `Commandes contenant ${water.name}` });
    await expect(productOrders.getByRole("row").filter({ hasText: number })).toContainText(
      "Partiellement reçue",
    );

    // Complete it from the list: each quantity defaults to what remains.
    await page.goto(`/commandes?q=${encodeURIComponent(number)}`);
    const row = page.getByRole("row").filter({ hasText: number });
    await expect(row).toContainText("Partiellement reçue");
    await row.getByRole("button", { name: /^Actions pour Commande / }).click();
    await page.getByRole("menuitem", { name: "Réceptionner" }).click();
    await expect(receptionSheet(page).getByLabel(`Quantité reçue, ${water.name}`)).toHaveValue(
      "15",
    );
    await expect(receptionSheet(page).getByLabel(`Quantité reçue, ${juice.name}`)).toHaveValue(
      "30",
    );
    await receptionSheet(page).getByRole("button", { name: "Enregistrer la réception" }).click();
    await expect(status(page, "Reçue")).toBeVisible();
    await expect(page.getByRole("button", { name: "Réceptionner" })).toBeHidden();
    await expect(page.getByText("Reçue le")).toBeVisible();

    // The supplier page lists both deliveries of the order.
    await page.goto(`/fournisseurs/${supplier.id}`);
    const history = page.getByRole("table", { name: "Historique d'approvisionnement" });
    await expect(history.getByRole("link", { name: number })).toHaveCount(3);
    await expect(page.getByTestId("measured-lead-time")).toBeVisible();

    expect(problems).toEqual([]);
  });

  test("annuler une commande en attente, et commander depuis une alerte", async ({
    page,
    problems,
  }) => {
    const baseURL = test.info().project.use.baseURL!;
    const { supplier, water } = await twoProducts(page.request, baseURL);
    const order = await apiCreate(page.request, baseURL, "purchase-orders", {
      supplier: supplier.id,
      lines: [{ product: water.id, quantity: 12 }],
    });

    await page.goto(`/commandes/${order.id}`);
    await expect(status(page, "En attente")).toBeVisible();
    await page.getByRole("button", { name: "Annuler la commande" }).click();
    const dialog = page.getByRole("alertdialog");
    await dialog.getByRole("button", { name: "Annuler la commande" }).click();
    await expect(dialog.getByText("Indiquez le motif de l'annulation.")).toBeVisible();
    await dialog.getByLabel("Motif de l'annulation").fill("Commande passée en double");
    await dialog.getByRole("button", { name: "Annuler la commande" }).click();
    await expect(page.getByText("Commande annulée")).toBeVisible();
    await expect(status(page, "Annulée")).toBeVisible();
    await expect(page.getByText("Annulation : Commande passée en double")).toBeVisible();
    await expect(page.getByRole("button", { name: "Réceptionner" })).toBeHidden();

    // An entry of 8 (threshold 20) opens a « Stock faible » alert; « Créer la commande »
    // starts an order with that product and its supplier.
    const entry = await page.request.post("/api/backend/movements", {
      data: { product: water.id, movement_type: "IN", quantity: 8 },
      headers: { Origin: new URL(baseURL).origin },
    });
    expect(entry.status()).toBe(201);
    await page.goto(`/alertes?q=${encodeURIComponent(water.reference as string)}`);
    const alert = page.getByRole("row").filter({ hasText: water.name });
    await alert.getByRole("button").last().click();
    await page.getByRole("menuitem", { name: "Créer la commande" }).click();
    await expect(page).toHaveURL(new RegExp(`/commandes/nouveau\\?produit=${water.id}$`));
    await expect(page.getByRole("combobox", { name: /^Fournisseur/ })).toHaveText(supplier.name);
    await expect(page.getByRole("combobox", { name: "Produit, ligne 1" })).toHaveText(water.name);
    await expect(page.getByLabel("Coût unitaire, ligne 1")).toHaveValue("180,00");

    expect(problems).toEqual([]);
  });
});

test.describe("gestionnaire", () => {
  test.use({ storageState: STORAGE.manager });

  test("le gestionnaire crée et réceptionne une commande", async ({ page, browser, problems }) => {
    const baseURL = test.info().project.use.baseURL!;
    const admin = await browser.newContext({ storageState: STORAGE.admin, baseURL });
    const { supplier, juice } = await twoProducts(admin.request, baseURL);
    await admin.close();

    await page.goto("/commandes");
    await expect(page.getByRole("heading", { level: 1, name: "Commandes" })).toBeVisible();
    await fillOrder(page, supplier, [[juice, "48"]]);
    await page.getByLabel("Remarques").fill("Livraison au dépôt de Tevragh Zeina");
    await page.getByRole("button", { name: "Créer la commande" }).click();
    await expect(status(page, "En attente")).toBeVisible();

    await page.getByRole("button", { name: "Réceptionner" }).click();
    await receptionSheet(page).getByRole("button", { name: "Enregistrer la réception" }).click();
    await expect(status(page, "Reçue")).toBeVisible();

    await page.goto(`/produits/${juice.id}`);
    await expect(page.getByText("48 unités", { exact: true }).first()).toBeVisible();

    expect(problems).toEqual([]);
  });
});
