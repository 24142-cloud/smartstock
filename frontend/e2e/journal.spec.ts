import { apiCreate, expect, STORAGE, test, uniqueTag } from "./fixtures";

test.describe("administrateur", () => {
  test.use({ storageState: STORAGE.admin });

  test("le journal montre une modification avec ses valeurs avant / après", async ({
    page,
    problems,
  }) => {
    const baseURL = test.info().project.use.baseURL!;
    const tag = uniqueTag();
    const category = await apiCreate(page.request, baseURL, "categories", {
      name: `Épices ${tag}`,
    });
    const renamed = await page.request.patch(`/api/backend/categories/${category.id}/`, {
      data: { name: `Épices et condiments ${tag}` },
      headers: { Origin: new URL(baseURL).origin },
    });
    expect(renamed.status()).toBe(200);

    await page.goto(`/journal?q=${encodeURIComponent(tag)}&objet=catalog.category`);
    await expect(page.getByRole("heading", { level: 1, name: "Journal" })).toBeVisible();
    const table = page.getByRole("table", { name: "Journal d'audit" });
    await expect(table.getByRole("row")).toHaveCount(3);
    const update = table.getByRole("row").nth(1);
    await expect(update).toContainText("Modification");
    await expect(update).toContainText("Mariem Sidi");

    await update.getByRole("button", { name: /^Détails : / }).click();
    await expect(page).toHaveURL(/entree=\d+/);
    const sheet = page.getByRole("dialog", { name: "Modification" });
    const changes = sheet.getByRole("table", { name: "Valeurs avant et après l'action" });
    await expect(changes.getByRole("row").nth(1)).toContainText(`Épices ${tag}`);
    await expect(changes.getByRole("row").nth(1)).toContainText(`Épices et condiments ${tag}`);

    // The URL reopens the same entry.
    await page.reload();
    await expect(page.getByRole("dialog", { name: "Modification" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page).not.toHaveURL(/entree=/);
    expect(problems).toEqual([]);
  });
});

test.describe("gestionnaire", () => {
  test.use({ storageState: STORAGE.manager });

  test("le gestionnaire est renvoyé du journal, et l'API le refuse (403)", async ({ page }) => {
    await page.goto("/journal");
    await expect(page).toHaveURL(/\/tableau-de-bord$/);
    await expect(
      page
        .getByRole("listitem")
        .filter({ hasText: "Cette page est réservée aux administrateurs." }),
    ).toBeVisible();
    await expect(
      page.getByRole("navigation", { name: "Navigation principale" }).getByRole("link", {
        name: "Journal",
      }),
    ).toHaveCount(0);

    const response = await page.request.get("/api/backend/audit-logs/");
    expect(response.status()).toBe(403);
    expect(await response.json()).toMatchObject({ type: "permission_denied" });
  });
});
