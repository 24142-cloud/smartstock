import { ACCOUNTS, expect, expectAccessible, signIn, test } from "./fixtures";

test.describe("smoke", () => {
  test("connexion puis tableau de bord du gestionnaire, sans erreur", async ({
    page,
    problems,
  }) => {
    await page.goto("/");
    await expect(page).toHaveURL(/\/connexion$/);
    await expect(page).toHaveTitle("Connexion · SmartStock");
    await expect(page.locator("html")).toHaveAttribute("lang", "fr");
    await expectAccessible(page);

    await signIn(page, ACCOUNTS.manager.email);

    await expect(page).toHaveURL(/\/tableau-de-bord$/);
    await expect(page.getByRole("heading", { level: 1, name: "Bonjour Ahmed" })).toBeVisible();
    await expect(page.getByRole("img", { name: /^Entrées et sorties/ })).toBeVisible();
    expect(problems).toEqual([]);
  });

  test("téléchargement d'un rapport PDF", async ({ page, problems }) => {
    await signIn(page, ACCOUNTS.manager.email);
    await expect(page).toHaveURL(/\/tableau-de-bord$/);
    await page.goto("/rapports");

    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: "Télécharger « État du stock » en PDF" }).click(),
    ]);
    expect(download.suggestedFilename()).toMatch(/^etat-du-stock-\d{4}-\d{2}-\d{2}\.pdf$/);
    const stream = await download.createReadStream();
    const head = await new Promise<string>((resolve, reject) => {
      stream.once("data", (chunk: Buffer | string) => resolve(chunk.toString().slice(0, 5)));
      stream.once("error", reject);
    });
    expect(head).toBe("%PDF-");
    expect(problems).toEqual([]);
  });
});
