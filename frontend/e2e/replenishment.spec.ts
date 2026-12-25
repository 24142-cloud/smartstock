import type { Locator, Page } from "@playwright/test";

import {
  ensureHistoryForecasts,
  expect,
  expectAccessible,
  HISTORY,
  launchReplenishment,
  STORAGE,
  test,
} from "./fixtures";

// Every test works on the recommendations of the latest run: one at a time.
test.describe.configure({ mode: "serial" });

const RANK: Record<string, number> = { Haute: 0, Moyenne: 1, Basse: 2 };

function table(page: Page): Locator {
  return page.getByRole("table", { name: "Recommandations de réapprovisionnement" });
}

function rowOf(page: Page, name: string): Locator {
  return table(page).getByRole("row").filter({ hasText: name });
}

/** The recommendations of the history products only (other tests add products). */
async function showHistory(page: Page) {
  await page
    .getByRole("searchbox", { name: "Rechercher un nom ou une référence" })
    .fill("E2E-HIST");
  await expect(rowOf(page, HISTORY.tea)).toBeVisible();
}

test.describe("réapprovisionnement", () => {
  test.describe("administrateur", () => {
    test.use({ storageState: STORAGE.admin });

    test("après une analyse, les recommandations sont triées par priorité et 3 recommandations de 2 fournisseurs donnent 2 commandes", async ({
      page,
      problems,
    }) => {
      test.setTimeout(300_000);
      await ensureHistoryForecasts(page.request, test.info().project.use.baseURL!);

      await page.goto("/analyses");
      const launch = page.getByRole("button", { name: "Lancer un module" });
      await expect(launch).toBeEnabled({ timeout: 60_000 });
      await launch.click();
      await page.getByRole("menuitem", { name: "Réapprovisionnement seul" }).click();
      await expect(page.getByText("Analyse lancée")).toBeVisible();
      const newest = page
        .getByRole("table", { name: "Historique des analyses" })
        .getByRole("row")
        .nth(1);
      await expect(newest).toContainText("Réapprovisionnement");
      await expect(newest.getByText("Terminée")).toBeVisible({ timeout: 120_000 });
      await newest.getByRole("button", { name: /^Détails/ }).click();
      await page
        .getByRole("dialog")
        .getByRole("link", { name: "Voir les recommandations" })
        .click();

      await expect(page).toHaveURL(/\/reapprovisionnement$/);
      await expect(
        page.getByRole("heading", { level: 1, name: "Réapprovisionnement" }),
      ).toBeVisible();
      await expect(page.getByText("Commandes à passer", { exact: true })).toBeVisible();
      // Default order: priority first (high, medium, low).
      await expect(table(page).getByRole("row").nth(1)).toBeVisible();
      await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
      const rows = await table(page).locator("tbody tr").allInnerTexts();
      const ranks = rows.map((text) => RANK[/\b(Haute|Moyenne|Basse)\b/.exec(text)?.[1] ?? ""]);
      expect(ranks).not.toContain(undefined);
      expect(ranks.length).toBeGreaterThan(0);
      expect(ranks).toEqual([...ranks].sort((a, b) => a! - b!));

      await showHistory(page);
      for (const name of [HISTORY.tea, HISTORY.sugar, HISTORY.milk]) {
        await rowOf(page, name)
          .getByRole("checkbox", { name: `Sélectionner ${name}` })
          .check();
      }
      await expect(
        page.getByText(/3 recommandations sélectionnées · 2 fournisseurs/),
      ).toBeVisible();
      await page.getByRole("button", { name: "Créer les commandes (3)" }).click();

      const dialog = page.getByRole("dialog", { name: "Créer 2 commandes" });
      await expect(
        dialog.getByRole("region", { name: "Commande Comptoir Atlantique Import" }),
      ).toContainText("2 lignes");
      await expect(
        dialog.getByRole("region", { name: "Commande Société Mauritanienne de Distribution" }),
      ).toContainText("1 ligne");
      await dialog.getByRole("button", { name: "Créer les 2 commandes" }).click();

      const toast = page.locator("[data-sonner-toast]").filter({ hasText: "2 commandes créées" });
      await expect(toast).toBeVisible();
      await expect(toast.getByRole("link", { name: /^CMD-\d{4}-\d+$/ })).toHaveCount(2);
      // Ordered recommendations leave the list of those to process.
      await expect(rowOf(page, HISTORY.milk)).toHaveCount(0);
      await expect(rowOf(page, HISTORY.tea)).toHaveCount(0);

      // The order lines point back to their recommendation.
      const number = await toast.getByRole("link").first().innerText();
      await toast.getByRole("link").first().click();
      await expect(page.getByRole("heading", { level: 1, name: number })).toBeVisible();
      await expect(page.getByText("En attente").first()).toBeVisible();
      expect(problems).toEqual([]);
    });

    test("ignorer une recommandation demande un motif", async ({ page, problems }) => {
      test.setTimeout(240_000);
      await launchReplenishment(page.request, test.info().project.use.baseURL!);
      await page.goto("/reapprovisionnement");
      await showHistory(page);

      const row = rowOf(page, HISTORY.batteries);
      await row.getByRole("button", { name: `Actions pour ${HISTORY.batteries}` }).click();
      await page.getByRole("menuitem", { name: "Ignorer" }).click();
      const dialog = page.getByRole("alertdialog", { name: "Ignorer la recommandation" });
      await dialog.getByRole("button", { name: "Ignorer la recommandation" }).click();
      await expect(
        dialog.getByText("Indiquez pourquoi cette recommandation est ignorée."),
      ).toBeVisible();
      await dialog.getByLabel("Motif").fill("Produit en fin de série, plus de réassort.");
      await dialog.getByRole("button", { name: "Ignorer la recommandation" }).click();
      await expect(page.getByText("Recommandation ignorée")).toBeVisible();
      await expect(row).toHaveCount(0);

      // Still in the history, with its reason.
      await page.goto("/reapprovisionnement?etat=DISMISSED&q=E2E-HIST-03");
      await rowOf(page, HISTORY.batteries)
        .getByRole("button", { name: HISTORY.batteries, exact: true })
        .click();
      await expect(page.getByRole("dialog", { name: HISTORY.batteries })).toContainText(
        "Produit en fin de série, plus de réassort.",
      );
      expect(problems).toEqual([]);
    });
  });

  test.describe("gestionnaire", () => {
    test.use({ storageState: STORAGE.manager });

    test("ouvre le détail, voit la simulation et crée la commande d'une recommandation", async ({
      page,
      problems,
      playwright,
    }) => {
      test.setTimeout(240_000);
      const baseURL = test.info().project.use.baseURL!;
      // Only an administrateur launches a run.
      const admin = await playwright.request.newContext({ baseURL, storageState: STORAGE.admin });
      await launchReplenishment(admin, baseURL);
      await admin.dispose();

      await page.goto("/reapprovisionnement");
      await expect(
        page.getByRole("heading", { level: 1, name: "Réapprovisionnement" }),
      ).toBeVisible();
      await showHistory(page);
      await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
      await expectAccessible(page);

      await rowOf(page, HISTORY.tea)
        .getByRole("button", { name: HISTORY.tea, exact: true })
        .click();
      const sheet = page.getByRole("dialog", { name: HISTORY.tea });
      await expect(sheet.getByText("Valeurs utilisées")).toBeVisible();
      await expect(sheet.getByText(/^Simulation sur \d+ mois$/)).toBeVisible();
      await expect(sheet.getByRole("img", { name: /^Stock simulé de / })).toBeVisible();
      await expect(
        sheet.getByRole("table", { name: "Politique recommandée et seuil actuel" }),
      ).toContainText("Jours de rupture");
      await expectAccessible(page, "[role=dialog]");

      await sheet.getByRole("button", { name: "Créer la commande" }).click();
      const dialog = page.getByRole("dialog", {
        name: "Créer la commande chez Comptoir Atlantique Import",
      });
      await expect(dialog).toBeVisible();
      await expectAccessible(page, "[role=dialog]:has(input[inputmode=decimal])");
      await dialog.getByRole("button", { name: "Créer la commande" }).click();
      await expect(
        page.locator("[data-sonner-toast]").filter({ hasText: "1 commande créée" }),
      ).toBeVisible();
      await expect(rowOf(page, HISTORY.tea)).toHaveCount(0);
      expect(problems).toEqual([]);
    });
  });
});
