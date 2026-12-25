import type { APIRequestContext } from "@playwright/test";

import { expect, expectAccessible, launchRun, STORAGE, test } from "./fixtures";

// The settings are shared by the whole suite: one test at a time, restored at the end.
test.describe.configure({ mode: "serial" });

type Matrix = { run_id: number | null; cells: { abc_class: string; product_count: number }[] };

async function classA(request: APIRequestContext): Promise<number> {
  const matrix = (await (
    await request.get("/api/backend/analytics/classifications/matrix")
  ).json()) as Matrix;
  return matrix.cells
    .filter((cell) => cell.abc_class === "A")
    .reduce((sum, cell) => sum + cell.product_count, 0);
}

async function restoreAbc(request: APIRequestContext, baseURL: string) {
  const response = await request.patch("/api/backend/settings", {
    data: { abc_threshold_a: "0.800", abc_threshold_b: "0.950" },
    headers: { Origin: new URL(baseURL).origin },
  });
  expect(response.status(), await response.text()).toBe(200);
}

test.describe("paramètres", () => {
  test.use({ storageState: STORAGE.admin });

  test("de nouveaux seuils ABC changent les classes à l'analyse suivante, et sont journalisés", async ({
    page,
    problems,
  }) => {
    test.setTimeout(300_000);
    const baseURL = test.info().project.use.baseURL!;
    await restoreAbc(page.request, baseURL);
    await launchRun(page.request, baseURL, "ABC_XYZ");
    const before = await classA(page.request);

    try {
      await page.goto("/parametres");
      await expect(page.getByRole("heading", { level: 1, name: "Paramètres" })).toBeVisible();
      await expectAccessible(page);

      // The API's rule is checked before sending: A must stay below B.
      const a = page.getByLabel("Seuil de la classe A");
      await a.fill("97");
      await page.getByRole("button", { name: "Enregistrer les paramètres" }).click();
      await expect(page.getByText("Le seuil A doit être inférieur au seuil B.")).toBeVisible();

      await page.getByLabel("Seuil de la classe B").fill("99,9");
      await a.fill("99");
      await page.getByRole("button", { name: "Enregistrer les paramètres" }).click();
      await expect(page.getByText("Paramètres enregistrés")).toBeVisible();
      await expect(page.getByRole("button", { name: "Enregistrer les paramètres" })).toHaveCount(0);
      await page.reload();
      await expect(page.getByLabel("Seuil de la classe A")).toHaveValue("99");

      // The next classification uses them: more products reach class A.
      await launchRun(page.request, baseURL, "ABC_XYZ");
      expect(await classA(page.request)).toBeGreaterThan(before);
      await page.goto("/classification");
      await expect(page.getByText(/Classe A/).first()).toBeVisible();

      await page.goto("/journal");
      await expect(
        page.getByRole("table").getByText("Paramètres du système").first(),
      ).toBeVisible();
      expect(problems).toEqual([]);
    } finally {
      await restoreAbc(page.request, baseURL);
      await launchRun(page.request, baseURL, "ABC_XYZ");
    }
  });

  test("le gestionnaire n'a pas accès aux paramètres", async ({ browser }) => {
    const context = await browser.newContext({
      storageState: STORAGE.manager,
      baseURL: test.info().project.use.baseURL!,
    });
    const page = await context.newPage();
    await page.goto("/parametres");
    await expect(page).toHaveURL(/\/tableau-de-bord/);
    await expect(page.getByText("Cette page est réservée aux administrateurs.")).toBeVisible();
    await context.close();
  });
});
