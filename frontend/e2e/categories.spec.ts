import { apiCreate, createCatalog, expect, STORAGE, test, uniqueTag } from "./fixtures";

test.use({ storageState: STORAGE.admin });

test("modifier puis supprimer une catégorie vide", async ({ page, problems }) => {
  const tag = uniqueTag();
  await apiCreate(page.request, test.info().project.use.baseURL!, "categories", {
    name: `Papeterie ${tag}`,
  });

  await page.goto(`/categories?q=${tag}`);
  await page.getByRole("button", { name: `Actions pour Papeterie ${tag}` }).click();
  await page.getByRole("menuitem", { name: "Modifier" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("textbox", { name: /^Nom/ }).fill(`Fournitures de bureau ${tag}`);
  await dialog.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByText("Catégorie enregistrée")).toBeVisible();

  await page.getByRole("button", { name: `Actions pour Fournitures de bureau ${tag}` }).click();
  await page.getByRole("menuitem", { name: "Supprimer" }).click();
  await page
    .getByRole("alertdialog")
    .getByRole("button", { name: "Supprimer la catégorie" })
    .click();
  await expect(page.getByText("Catégorie supprimée")).toBeVisible();
  await expect(page.getByText("Aucune catégorie ne correspond à cette recherche")).toBeVisible();
  expect(problems).toEqual([]);
});

test("une catégorie qui contient des produits actifs ne peut pas être supprimée", async ({
  page,
}) => {
  const tag = uniqueTag();
  await createCatalog(page.request, test.info().project.use.baseURL!, tag);

  await page.goto(`/categories?q=${tag}`);
  const row = page.getByRole("row").filter({ hasText: `Boissons ${tag}` });
  await expect(row).toContainText("1");
  await row.getByRole("button", { name: /Actions pour/ }).click();
  await page.getByRole("menuitem", { name: "Supprimer" }).click();
  await page
    .getByRole("alertdialog")
    .getByRole("button", { name: "Supprimer la catégorie" })
    .click();

  await expect(page.getByText("Suppression impossible")).toBeVisible();
  await expect(
    page.getByText(
      "Impossible de supprimer cette catégorie : 1 produit actif y est rattaché. Archivez-les ou changez-les de catégorie.",
    ),
  ).toBeVisible();
});

test("voir les produits d'une catégorie", async ({ page, problems }) => {
  const tag = uniqueTag();
  const { product } = await createCatalog(page.request, test.info().project.use.baseURL!, tag);

  await page.goto(`/categories?q=${tag}`);
  await page.getByRole("button", { name: `Boissons ${tag}`, exact: true }).click();
  const sheet = page.getByRole("dialog");
  await expect(sheet).toContainText("1 produit actif.");
  await sheet.getByRole("link", { name: product.name }).click();
  await expect(page).toHaveURL(new RegExp(`/produits/${product.id}$`));
  expect(problems).toEqual([]);
});
