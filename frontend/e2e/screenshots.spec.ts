import type { Page } from "@playwright/test";

import { expect, STORAGE, test } from "./fixtures";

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

  test("compte-gestionnaire", async ({ page }) => {
    await page.goto("/compte");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await noHorizontalOverflow(page);
    await page.screenshot({ path: `${OUT}/compte-gestionnaire.png` });
  });
});
