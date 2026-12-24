import { readFile } from "node:fs/promises";

import type { Download, Page } from "@playwright/test";

import { apiCreate, createCatalog, expect, STORAGE, test, uniqueTag } from "./fixtures";

const REPORTS = [
  { title: "État du stock", slug: "etat-du-stock" },
  { title: "Performance des produits", slug: "performance-des-produits" },
  { title: "Historique des mouvements", slug: "mouvements" },
] as const;

/** Today in the business time zone, as the file names write it. */
function today(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Africa/Nouakchott" }).format(new Date());
}

async function downloaded(page: Page, button: string): Promise<{ file: Download; bytes: Buffer }> {
  const [file] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: button }).click(),
  ]);
  return { file, bytes: await readFile(await file.path()) };
}

/** A real PDF: header, at least one page, end-of-file marker. */
function expectPdf(bytes: Buffer) {
  expect(bytes.subarray(0, 5).toString("latin1")).toBe("%PDF-");
  expect(bytes.toString("latin1")).toMatch(/\/Type\s*\/Page\b/);
  expect(bytes.subarray(-1024).toString("latin1")).toContain("%%EOF");
}

/** A real workbook: a zip archive holding the workbook and its sheets. */
function expectWorkbook(bytes: Buffer) {
  expect(bytes.subarray(0, 2).toString("latin1")).toBe("PK");
  const names = bytes.toString("latin1");
  expect(names).toContain("xl/workbook.xml");
  expect(names).toContain("xl/worksheets/sheet1.xml");
}

// The catalog is written by an admin (a gestionnaire reads it); the smoke suite downloads a
// report as the gestionnaire.
test.describe("rapports", () => {
  test.use({ storageState: STORAGE.admin });

  test("chaque rapport se télécharge en PDF et en Excel", async ({ page, problems }) => {
    test.setTimeout(120_000);
    const baseURL = test.info().project.use.baseURL!;
    const { product } = await createCatalog(page.request, baseURL, uniqueTag());
    await apiCreate(page.request, baseURL, "movements", {
      product: product.id,
      movement_type: "IN",
      quantity: 40,
    });
    await apiCreate(page.request, baseURL, "movements", {
      product: product.id,
      movement_type: "OUT",
      reason: "SALE",
      quantity: 12,
    });

    await page.goto("/rapports");
    await expect(page.getByRole("heading", { level: 1, name: "Rapports" })).toBeVisible();

    for (const report of REPORTS) {
      const pdf = await downloaded(page, `Télécharger « ${report.title} » en PDF`);
      expect(pdf.file.suggestedFilename()).toBe(`${report.slug}-${today()}.pdf`);
      expectPdf(pdf.bytes);

      const xlsx = await downloaded(page, `Télécharger « ${report.title} » en Excel`);
      expect(xlsx.file.suggestedFilename()).toBe(`${report.slug}-${today()}.xlsx`);
      expectWorkbook(xlsx.bytes);
    }
    expect(problems).toEqual([]);
  });

  test("l'aperçu montre le tableau du fichier, filtré", async ({ page, problems }) => {
    const baseURL = test.info().project.use.baseURL!;
    const { category, product } = await createCatalog(page.request, baseURL, uniqueTag());

    await page.goto("/rapports");
    const card = page.getByRole("region", { name: "État du stock" });
    await card.getByRole("button", { name: "Catégorie" }).click();
    await page.getByRole("option", { name: category.name }).click();
    await page.keyboard.press("Escape");
    await card.getByRole("button", { name: "Aperçu" }).click();

    const table = card.getByRole("table", { name: "Produits" });
    await expect(table.getByRole("row")).toHaveCount(2);
    await expect(table.getByRole("row").nth(1)).toContainText(product.name);
    await expect(table.getByRole("row").nth(1)).toContainText("Rupture");
    await expect(card.getByText("Produits (1)")).toBeVisible();
    expect(problems).toEqual([]);
  });

  test("une période trop longue est refusée avec un message clair", async ({ page }) => {
    await page.goto("/compte");
    const response = await page.request.get(
      "/api/backend/reports/movements/?date_from=2020-01-01&date_to=2024-01-02&format=pdf",
    );

    expect(response.status()).toBe(400);
    expect(response.headers()["content-type"]).toContain("application/json");
    expect(await response.json()).toMatchObject({
      errors: { date_from: ["La période ne peut pas dépasser 3 ans."] },
    });
  });
});

test.describe("tableau de bord", () => {
  test.use({ storageState: STORAGE.admin });

  test("« Exporter » télécharge l'état du stock en PDF", async ({ page, problems }) => {
    await page.goto("/tableau-de-bord");
    const pdf = await downloaded(page, "Exporter l'état du stock en PDF");

    expect(pdf.file.suggestedFilename()).toBe(`etat-du-stock-${today()}.pdf`);
    expectPdf(pdf.bytes);
    expect(problems).toEqual([]);
  });
});
