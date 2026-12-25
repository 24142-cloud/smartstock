import { readFile } from "node:fs/promises";

import { createCatalog, expect, STORAGE, test, uniqueTag } from "./fixtures";

test.describe("administrateur", () => {
  test.use({ storageState: STORAGE.admin });

  test("créer un produit, le modifier et l'archiver", async ({ page, problems }) => {
    const tag = uniqueTag();

    // 1. A category, from its dialog.
    await page.goto("/categories");
    await page.getByRole("button", { name: "Nouvelle catégorie" }).first().click();
    const dialog = page.getByRole("dialog");
    await dialog.getByRole("textbox", { name: /^Nom/ }).fill(`Épicerie ${tag}`);
    await dialog.getByLabel("Description").fill("Riz, pâtes, conserves");
    await dialog.getByRole("button", { name: "Créer la catégorie" }).click();
    await expect(page.getByText("Catégorie créée")).toBeVisible();

    // 2. A supplier, on its form page; the API's phone rule shows on the field.
    await page.goto("/fournisseurs/nouveau");
    await page.getByLabel("Raison sociale").fill(`Comptoir du Fleuve ${tag}`);
    await page.getByLabel("Personne à contacter").fill("Aïcha Mint Ahmed");
    await page.getByLabel("Téléphone").fill("0612");
    await page.getByRole("button", { name: "Créer le fournisseur" }).click();
    await expect(
      page.getByText("Saisissez un numéro au format +222 suivi de 8 chiffres."),
    ).toBeVisible();
    await page.getByLabel("Téléphone").fill("+222 45 25 77 10");
    await page.getByLabel("Délai de livraison").fill("10");
    await page.getByRole("button", { name: "Créer le fournisseur" }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(`Comptoir du Fleuve ${tag}`);

    // 3. A product; a used reference is refused by the API on the right field.
    await page.goto("/produits/nouveau");
    await page.getByLabel("Nom du produit").fill(`Riz parfumé 5 kg ${tag}`);
    await page.getByLabel("Référence").fill(`epi-${tag}`);
    await page.getByRole("combobox", { name: /^Catégorie/ }).click();
    await page.getByRole("option", { name: `Épicerie ${tag}` }).click();
    await page.getByRole("combobox", { name: /^Fournisseur/ }).click();
    await page.getByRole("option", { name: new RegExp(`Comptoir du Fleuve ${tag}`) }).click();
    await page.getByLabel("Prix unitaire").fill("450,50");
    await page.getByLabel("Seuil minimal").fill("15");
    await page.getByRole("button", { name: "Créer le produit" }).click();

    await expect(page.getByRole("heading", { level: 1 })).toHaveText(`Riz parfumé 5 kg ${tag}`);
    await expect(page.getByText(`EPI-${tag}`).first()).toBeVisible();
    await expect(page.getByText("Rupture")).toBeVisible();
    const productUrl = page.url();

    await page.goto("/produits/nouveau");
    await page.getByLabel("Nom du produit").fill("Doublon");
    await page.getByLabel("Référence").fill(`EPI-${tag}`);
    await page.getByRole("combobox", { name: /^Catégorie/ }).click();
    await page.getByRole("option", { name: `Épicerie ${tag}` }).click();
    await page.getByRole("combobox", { name: /^Fournisseur/ }).click();
    await page.getByRole("option", { name: new RegExp(`Comptoir du Fleuve ${tag}`) }).click();
    await page.getByLabel("Prix unitaire").fill("10");
    await page.getByLabel("Seuil minimal").fill("0");
    await page.getByRole("button", { name: "Créer le produit" }).click();
    await expect(page.getByText("Cette référence est déjà utilisée.")).toBeVisible();
    await expect(page.getByLabel("Référence")).toHaveAttribute("aria-invalid", "true");

    // 4. Edit it.
    await page.goto(productUrl);
    await page.getByRole("button", { name: "Plus d'actions sur le produit" }).click();
    await page.getByRole("menuitem", { name: "Modifier" }).click();
    await expect(page).toHaveURL(/\/modifier$/);
    await page.getByRole("textbox", { name: "Seuil minimal" }).fill("25");
    await page.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page).toHaveURL(productUrl);
    await expect(page.getByText("Produit enregistré")).toBeVisible();
    await expect(page.getByText("25 unités")).toBeVisible();

    // 5. Archive it: it leaves the list and shows under « Archivés ».
    await page.getByRole("button", { name: "Plus d'actions sur le produit" }).click();
    await page.getByRole("menuitem", { name: "Archiver" }).click();
    await page
      .getByRole("alertdialog")
      .getByRole("button", { name: "Archiver le produit" })
      .click();
    await expect(page.getByText("Produit archivé")).toBeVisible();
    await expect(page.getByText("Archivé", { exact: true })).toBeVisible();

    await page.goto(`/produits?q=${tag}`);
    await expect(page.getByText("Aucun produit ne correspond à ces critères")).toBeVisible();
    await page.goto(`/produits?q=${tag}&archives=1`);
    await expect(page.getByRole("link", { name: `Riz parfumé 5 kg ${tag}` })).toBeVisible();
    expect(problems).toEqual([]);
  });

  test("rechercher par référence", async ({ page, problems }) => {
    const tag = uniqueTag();
    await createCatalog(page.request, test.info().project.use.baseURL!, tag);

    await page.goto("/produits");
    await page
      .getByRole("searchbox", { name: "Rechercher un nom ou une référence" })
      .fill(`boi-${tag.toLowerCase()}`);
    await expect(page).toHaveURL(new RegExp(`q=boi-${tag.toLowerCase()}`));
    await expect(page.getByRole("link", { name: `Eau minérale 1,5 L ${tag}` })).toBeVisible();
    await expect(page.getByRole("row")).toHaveCount(2);

    // ⌘K finds it too and opens its page.
    await page.keyboard.press("Control+k");
    await page
      .getByPlaceholder("Rechercher une page, un produit ou une action…")
      .fill(`BOI-${tag}`);
    await page.getByRole("option", { name: new RegExp(`Eau minérale 1,5 L ${tag}`) }).click();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(`Eau minérale 1,5 L ${tag}`);
    expect(problems).toEqual([]);
  });

  test("filtrer par catégorie puis exporter en CSV", async ({ page, problems }) => {
    const tag = uniqueTag();
    const { category } = await createCatalog(page.request, test.info().project.use.baseURL!, tag);

    await page.goto(`/produits?categorie=${category.id}`);
    await expect(
      page.getByRole("button", { name: `Retirer le filtre Boissons ${tag}` }),
    ).toBeVisible();
    await expect(page.getByRole("row")).toHaveCount(2);

    const download = page.waitForEvent("download");
    await page.getByRole("button", { name: "Exporter" }).click();
    const file = await download;
    expect(file.suggestedFilename()).toMatch(/^produits-\d{4}-\d{2}-\d{2}\.csv$/);
    const csv = await readFile((await file.path())!, "utf8");
    // The class is empty until a classification runs (another test may run one: CZ).
    expect(csv.split("\r\n")[1]).toMatch(
      new RegExp(
        `^BOI-${tag};Eau minérale 1,5 L ${tag};Boissons ${tag};Sahel Distribution ${tag};Rupture;0;20;180,00;0,00;(CZ)?$`,
      ),
    );
    expect(problems).toEqual([]);
  });
});

test.describe("gestionnaire", () => {
  test.use({ storageState: STORAGE.manager });

  test("le gestionnaire voit le stock et son statut, sans action d'écriture", async ({
    page,
    browser,
    problems,
  }) => {
    const baseURL = test.info().project.use.baseURL!;
    const admin = await browser.newContext({ storageState: STORAGE.admin, baseURL });
    const tag = uniqueTag();
    const { product, supplier } = await createCatalog(admin.request, baseURL, tag);
    await admin.close();

    await page.goto(`/produits?q=${tag}`);
    const row = page.getByRole("row").filter({ hasText: `BOI-${tag}` });
    await expect(row).toContainText("Rupture");
    await expect(row).toContainText("seuil 20");
    await expect(page.getByRole("link", { name: "Nouveau produit" })).toHaveCount(0);
    await row.getByRole("button", { name: /Actions pour/ }).click();
    await expect(page.getByRole("menuitem", { name: "Voir la fiche" })).toBeVisible();
    await expect(page.getByRole("menuitem", { name: "Modifier" })).toHaveCount(0);
    await page.keyboard.press("Escape");

    await page.goto(`/produits/${product.id}`);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(`Eau minérale 1,5 L ${tag}`);
    await expect(page.getByText("0 unité", { exact: true })).toBeVisible();
    // Both roles record movements; only the administrator edits or archives.
    await expect(page.getByRole("button", { name: "Enregistrer une sortie" })).toBeVisible();
    await page.getByRole("button", { name: "Plus d'actions sur le produit" }).click();
    await expect(page.getByRole("menuitem", { name: "Enregistrer un ajustement" })).toBeVisible();
    await expect(page.getByRole("menuitem", { name: "Modifier" })).toHaveCount(0);
    await expect(page.getByRole("menuitem", { name: "Archiver" })).toHaveCount(0);
    await page.keyboard.press("Escape");

    await page.goto(`/fournisseurs/${supplier.id}`);
    await expect(page.getByRole("link", { name: `Eau minérale 1,5 L ${tag}` })).toBeVisible();
    await expect(page.getByRole("link", { name: "Modifier" })).toHaveCount(0);

    // The form pages send them back, and the API refuses every write (403).
    await page.goto(`/produits/${product.id}/modifier`);
    await expect(page).toHaveURL(/\/tableau-de-bord$/);
    const origin = { Origin: new URL(baseURL).origin };
    const writes = [
      page.request.post("/api/backend/categories", { data: { name: `X ${tag}` }, headers: origin }),
      page.request.patch(`/api/backend/products/${product.id}`, {
        data: { min_threshold: 1 },
        headers: origin,
      }),
      page.request.delete(`/api/backend/suppliers/${supplier.id}`, { headers: origin }),
    ];
    for (const response of await Promise.all(writes)) {
      expect(response.status()).toBe(403);
      expect(await response.json()).toMatchObject({ type: "permission_denied" });
    }
    expect(problems).toEqual([]);
  });
});
