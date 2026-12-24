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
});
