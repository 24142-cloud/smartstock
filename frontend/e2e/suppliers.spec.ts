import { createCatalog, expect, STORAGE, test, uniqueTag } from "./fixtures";

test.use({ storageState: STORAGE.admin });

test("modifier un fournisseur et voir les produits qu'il livre", async ({ page, problems }) => {
  const tag = uniqueTag();
  const { supplier, product } = await createCatalog(
    page.request,
    test.info().project.use.baseURL!,
    tag,
  );

  await page.goto(`/fournisseurs?q=${tag}`);
  const row = page.getByRole("row").filter({ hasText: supplier.name });
  await expect(row).toContainText("6 j");
  await expect(row).toContainText("+222\u00a036\u00a011\u00a022\u00a033");
  await row.getByRole("link", { name: supplier.name }).click();

  await expect(page.getByRole("heading", { level: 1 })).toHaveText(supplier.name);
  await expect(page.getByRole("link", { name: product.name })).toBeVisible();

  await page.getByRole("link", { name: "Modifier" }).click();
  await page.getByLabel("Délai de livraison").fill("400");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByText("Le délai doit être compris entre 1 et 365 jours.")).toBeVisible();
  await page.getByLabel("Délai de livraison").fill("12");
  await page.getByLabel("Adresse email").fill("Commandes@Sahel-Distribution.mr");
  await page.getByRole("button", { name: "Enregistrer" }).click();

  await expect(page.getByText("Fournisseur enregistré")).toBeVisible();
  await expect(page.getByText("12 jours")).toBeVisible();
  // The API stores the address in lower case.
  await expect(page.getByRole("link", { name: "commandes@sahel-distribution.mr" })).toBeVisible();
  expect(problems).toEqual([]);
});

test("un fournisseur qui livre des produits actifs ne peut pas être supprimé", async ({ page }) => {
  const tag = uniqueTag();
  const { supplier } = await createCatalog(page.request, test.info().project.use.baseURL!, tag);

  await page.goto(`/fournisseurs/${supplier.id}`);
  await page.getByRole("button", { name: "Supprimer" }).click();
  await page
    .getByRole("alertdialog")
    .getByRole("button", { name: "Supprimer le fournisseur" })
    .click();

  await expect(page.getByText("Suppression impossible")).toBeVisible();
  await expect(page.getByText(/1 produit actif lui est associé/)).toBeVisible();
});
