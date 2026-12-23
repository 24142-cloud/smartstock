import path from "node:path";
import { fileURLToPath } from "node:url";

import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const SCREENSHOTS = fileURLToPath(new URL("../../../docs/screenshots/design", import.meta.url));
const THEMES = ["light", "dark"] as const;
// Screenshots at the reference laptop / projector viewport (1920×1080 at 150 %); the full
// set of widths comes with the Phase 8 review.
const VIEWPORTS = [{ name: "1280", width: 1280, height: 720 }] as const;
// Widths where the product table must fit without scrolling sideways.
const FIT_WIDTHS = [1280, 1366, 1440] as const;

const problemsByPage = new WeakMap<Page, string[]>();

/** Every test fails on a console error or an uncaught exception (hydration included). */
test.afterEach(({ page }) => {
  expect(problemsByPage.get(page) ?? []).toEqual([]);
});

/** Opens a page in the given theme and waits until fonts and charts are drawn. */
async function open(page: Page, url: string, theme: (typeof THEMES)[number]) {
  let problems = problemsByPage.get(page);
  if (!problems) {
    const list: string[] = [];
    problems = list;
    problemsByPage.set(page, list);
    page.on("console", (message) => {
      if (message.type() === "error") list.push(message.text().slice(0, 500));
    });
    page.on("pageerror", (error) => list.push(error.message));
  }
  await page.addInitScript((value) => localStorage.setItem("theme", value), theme);
  await page.emulateMedia({ reducedMotion: "reduce", colorScheme: theme });
  await page.goto(url);
  await expect(page.locator("h1").first()).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  // Interact only once the streamed content has hydrated.
  await page.waitForLoadState("networkidle");
  return problems;
}

for (const theme of THEMES) {
  test(`/design has no accessibility violation (${theme})`, async ({ page }) => {
    await open(page, "/design", theme);
    await expect(page.locator("canvas")).toHaveCount(3);

    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();

    expect(
      results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target).join(", ")}`),
    ).toEqual([]);
  });

  test(`/design/exemple has no accessibility violation (${theme})`, async ({ page }) => {
    await open(page, "/design/exemple", theme);
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    expect(results.violations.map((v) => v.id)).toEqual([]);
  });

  for (const viewport of VIEWPORTS) {
    test(`screenshots ${theme} ${viewport.name}px`, async ({ page }) => {
      await page.setViewportSize({ width: viewport.width, height: viewport.height });
      await open(page, "/design", theme);
      await expect(page.locator("canvas")).toHaveCount(3);
      await page.screenshot({
        path: path.join(SCREENSHOTS, `design-${theme}-${viewport.name}.png`),
        fullPage: true,
      });
      await open(page, "/design/exemple", theme);
      await expect(page.getByRole("table", { name: "Produits" })).toBeVisible();
      await page.screenshot({
        path: path.join(SCREENSHOTS, `exemple-${theme}-${viewport.name}.png`),
        fullPage: viewport.width < 1000,
      });
    });
  }
}

for (const width of FIT_WIDTHS) {
  test(`nothing overflows at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await open(page, "/design/exemple", "light");
    const sizes = await page.evaluate(() => {
      const box = document.querySelector<HTMLElement>('[data-slot="table-container"]');
      return {
        page: document.documentElement.scrollWidth - window.innerWidth,
        table: box ? box.scrollWidth - box.clientWidth : -1,
      };
    });
    expect(sizes).toEqual({ page: 0, table: 0 });
  });
}

for (const url of ["/design", "/design/exemple"]) {
  test(`${url} shows no narrow no-break space`, async ({ page }) => {
    // Plus Jakarta Sans has no glyph for U+202F: "1 800" would render "1800".
    await open(page, url, "light");
    const text = await page.evaluate(() => document.body.innerText);
    expect(text.includes("\u202f")).toBe(false);
  });
}

test.describe("keyboard", () => {
  test("skip link, then ⌘K palette opens the movement sheet", async ({ page }) => {
    await open(page, "/design", "light");
    // The charts draw only after hydration: wait for them before using the keyboard.
    await expect(page.locator("canvas")).toHaveCount(3);

    await page.keyboard.press("Tab");
    await expect(page.getByRole("link", { name: "Aller au contenu" })).toBeFocused();

    await page.keyboard.press("ControlOrMeta+k");
    const palette = page.getByRole("dialog", { name: "Palette de commandes" });
    await expect(palette).toBeVisible();
    await page.keyboard.type("sortie");
    await page.keyboard.press("Enter");

    const sheet = page.getByRole("dialog", { name: "Nouveau mouvement de stock" });
    await expect(sheet).toBeVisible();
    await expect(sheet.getByRole("radio", { name: "Sortie" })).toHaveAttribute(
      "aria-checked",
      "true",
    );

    await page.keyboard.press("Escape");
    await expect(sheet).toBeHidden();
  });

  test("movement form shows French errors on the right fields", async ({ page }) => {
    await open(page, "/design", "light");
    await page.getByRole("button", { name: "Enregistrer une sortie" }).first().click();
    const sheet = page.getByRole("dialog", { name: "Nouveau mouvement de stock" });

    await sheet.getByRole("button", { name: "Enregistrer la sortie" }).click();

    await expect(sheet.getByText("Choisissez un produit.")).toBeVisible();
    await expect(sheet.getByText("Choisissez le motif de la sortie.")).toBeVisible();
    await expect(sheet.getByRole("combobox", { name: /Produit/ })).toHaveAttribute(
      "aria-invalid",
      "true",
    );
  });

  test("table sorts and row menu opens from the keyboard", async ({ page }) => {
    await open(page, "/design/exemple", "light");
    const table = page.getByRole("table", { name: "Produits" });
    const stock = table.getByRole("columnheader", { name: /Stock/ });

    await stock.getByRole("button").focus();
    await page.keyboard.press("Enter");
    await expect(stock).toHaveAttribute("aria-sort", "ascending");

    const firstActions = table.getByRole("button", { name: /^Actions pour / }).first();
    await firstActions.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("menuitem", { name: "Voir la fiche" })).toBeVisible();
    await page.keyboard.press("ArrowDown");
    await expect(page.getByRole("menuitem", { name: "Enregistrer une entrée" })).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(firstActions).toBeFocused();
  });

  test("sidebar collapses and the filter chips can be removed", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await open(page, "/design/exemple", "light");

    await page.getByRole("button", { name: "Replier la barre latérale" }).click();
    await expect(
      page
        .getByRole("navigation", { name: "Navigation principale" })
        .getByRole("link", { name: "Produits", exact: true }),
    ).toHaveAttribute("aria-current", "page");
    await page.getByRole("button", { name: "Déplier la barre latérale" }).click();

    await page.getByRole("button", { name: "État du stock" }).click();
    await page.getByRole("option", { name: /Rupture/ }).click();
    await page.keyboard.press("Escape");
    await expect(page.getByText("1–4 sur 4")).toBeVisible();
    await page.getByRole("button", { name: "Retirer le filtre Rupture" }).click();
    await expect(page.getByText("1–25 sur 60")).toBeVisible();
  });
});
