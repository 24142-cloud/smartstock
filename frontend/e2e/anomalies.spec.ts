import type { Browser, Page } from "@playwright/test";

import {
  createBurstAnomaly,
  expect,
  expectAccessible,
  STORAGE,
  test,
  type Created,
} from "./fixtures";

// Detection runs one at a time: the tests share the queue.
test.describe.configure({ mode: "serial" });

/** As the admin (only an admin launches a detection), whoever runs the test. */
async function burstAsAdmin(browser: Browser) {
  const baseURL = test.info().project.use.baseURL!;
  const context = await browser.newContext({ storageState: STORAGE.admin, baseURL });
  try {
    return await createBurstAnomaly(context.request, baseURL);
  } finally {
    await context.close();
  }
}

async function reviewFromTheList(page: Page, product: Created, anomalyId: number) {
  await page.goto("/anomalies");
  await expect(page.getByRole("heading", { level: 1, name: "Anomalies" })).toBeVisible();
  await page
    .getByRole("searchbox", { name: "Produit ou référence" })
    .fill(String(product.reference));
  const table = page.getByRole("table", { name: "Anomalies : nouvelles" });
  const row = table.getByRole("row").filter({ hasText: "Rafale de mouvements" });
  await expect(row).toHaveCount(1);
  await expect(row).toContainText(product.name);
  await row.getByText("Rafale de mouvements").click();
  await expect(page).toHaveURL(new RegExp(`/anomalies/${anomalyId}$`));
  await expect(page.getByRole("heading", { level: 1, name: "Rafale de mouvements" })).toBeVisible();
  await expect(
    page.getByText(/^\d+ (sorties|mouvements) de .* en \d+\smin/).filter({ visible: true }),
  ).toBeVisible();
}

test.describe("anomalies", () => {
  test.describe("administrateur", () => {
    test.use({ storageState: STORAGE.admin });

    test("une rafale est détectée, expliquée puis confirmée ; la page passe axe", async ({
      page,
      browser,
      problems,
    }) => {
      test.setTimeout(240_000);
      const { product, anomalyId } = await burstAsAdmin(browser);

      await reviewFromTheList(page, product, anomalyId);
      await expect(page.getByRole("img", { name: /mouvements du produit/ })).toBeVisible();
      await expectAccessible(page);

      await page.getByRole("radio", { name: /Confirmée/ }).click();
      await page.getByLabel("Commentaire (facultatif)").fill("Saisie en double, corrigée.");
      await page.getByRole("button", { name: "Marquer comme confirmée" }).click();
      await expect(page.getByText("Vérification enregistrée")).toBeVisible();
      await expect(page.getByText(/^Confirmée par Mariem Sidi le/)).toBeVisible();

      // It left « Nouvelles » for « Confirmées ».
      await page.goto(`/anomalies?statut=confirmees&q=${String(product.reference)}`);
      await expect(
        page.getByRole("table", { name: "Anomalies : confirmées" }).getByRole("row").nth(1),
      ).toContainText(product.name);
      await expectAccessible(page);
      expect(problems).toEqual([]);
    });
  });

  test.describe("gestionnaire", () => {
    test.use({ storageState: STORAGE.manager });

    test("le gestionnaire justifie une anomalie, avec un commentaire obligatoire", async ({
      page,
      browser,
      problems,
    }) => {
      test.setTimeout(240_000);
      const { product, anomalyId } = await burstAsAdmin(browser);

      await reviewFromTheList(page, product, anomalyId);
      await page.getByRole("radio", { name: /Justifiée/ }).click();
      await page.getByRole("button", { name: "Marquer comme justifiée" }).click();
      await expect(
        page.getByText("Le commentaire est obligatoire pour une anomalie justifiée."),
      ).toBeVisible();

      await page.getByLabel("Commentaire").fill("Inventaire tournant du rayon.");
      await page.getByRole("button", { name: "Marquer comme justifiée" }).click();
      await expect(page.getByText("Vérification enregistrée")).toBeVisible();
      await expect(page.getByText(/^Justifiée par Ahmed Vall le/)).toBeVisible();

      // The product page lists it too.
      await page.goto(`/produits/${product.id}?onglet=anomalies`);
      const table = page.getByRole("table", { name: "Anomalies du produit" });
      await expect(table.getByRole("row").nth(1)).toContainText("Justifiée");
      expect(problems).toEqual([]);
    });
  });
});
