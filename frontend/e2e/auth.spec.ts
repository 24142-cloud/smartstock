import { ACCOUNTS, expect, formAlert, signIn, STORAGE, test } from "./fixtures";

test.describe("authentification", () => {
  test("connexion administrateur", async ({ page, problems }) => {
    await signIn(page, ACCOUNTS.admin.email);

    await expect(page).toHaveURL(/\/tableau-de-bord$/);
    const sidebar = page.getByRole("navigation", { name: "Navigation principale" });
    await expect(sidebar.getByRole("link", { name: "Utilisateurs" })).toBeVisible();
    await expect(page.getByText(ACCOUNTS.admin.name).first()).toBeVisible();
    await expect(page.getByText("Administrateur", { exact: true }).first()).toBeVisible();
    expect(problems).toEqual([]);
  });

  test("connexion gestionnaire", async ({ page, problems }) => {
    await signIn(page, ACCOUNTS.manager.email);

    // Both roles land on the dashboard.
    await expect(page).toHaveURL(/\/tableau-de-bord$/);
    await expect(page.getByRole("heading", { level: 1, name: "Bonjour Ahmed" })).toBeVisible();
    await expect(page.getByText("Gestionnaire de stock").first()).toBeVisible();
    await expect(page.getByRole("link", { name: "Utilisateurs" })).toHaveCount(0);
    expect(problems).toEqual([]);
  });

  test("identifiants invalides", async ({ page }) => {
    await signIn(page, ACCOUNTS.manager.email, "mauvais-mot-de-passe");

    await expect(formAlert(page)).toHaveText("Email ou mot de passe incorrect.");
    await expect(page).toHaveURL(/\/connexion/);
  });

  test("retour à la page demandée après la connexion", async ({ page }) => {
    await page.goto("/compte");
    await expect(page).toHaveURL(/\/connexion\?next=%2Fcompte$/);

    await page.getByLabel("Adresse email").fill(ACCOUNTS.admin.email);
    await page
      .getByLabel("Mot de passe", { exact: true })
      .fill(process.env.DEMO_PASSWORD ?? "SmartStock-Demo-2026");
    await page.getByRole("button", { name: "Se connecter" }).click();

    await expect(page).toHaveURL(/\/compte$/);
  });

  test("déconnexion puis retour impossible sans reconnexion", async ({ page, problems }) => {
    await signIn(page, ACCOUNTS.admin.email);
    await expect(page).toHaveURL(/\/tableau-de-bord$/);

    await page.getByRole("button", { name: `Menu de ${ACCOUNTS.admin.name}` }).click();
    await page.getByRole("menuitem", { name: "Se déconnecter" }).click();

    await expect(page).toHaveURL(/\/connexion$/);
    expect(
      (await page.context().cookies()).filter((cookie) => cookie.name.startsWith("ss_")),
    ).toEqual([]);
    await page.goBack();
    await page.goto("/utilisateurs");
    await expect(page).toHaveURL(/\/connexion\?next=%2Futilisateurs$/);
    expect(problems).toEqual([]);
  });

  test("aucun jeton dans localStorage ni dans les cookies lisibles", async ({ page }) => {
    await signIn(page, ACCOUNTS.manager.email);
    await expect(page).toHaveURL(/\/tableau-de-bord$/);

    const storage = await page.evaluate(() => ({
      local: JSON.stringify({ ...localStorage }),
      session: JSON.stringify({ ...sessionStorage }),
      cookies: document.cookie,
    }));
    expect(storage.local).not.toMatch(/eyJ/);
    expect(storage.session).not.toMatch(/eyJ/);
    expect(storage.cookies).not.toMatch(/ss_access|ss_refresh|eyJ/);

    const cookies = await page.context().cookies();
    for (const name of ["ss_access", "ss_refresh"]) {
      const cookie = cookies.find((item) => item.name === name);
      expect(cookie?.httpOnly).toBe(true);
      expect(cookie?.sameSite).toBe("Lax");
    }
  });
});

test.describe("gestionnaire", () => {
  test.use({ storageState: STORAGE.manager });

  test("le gestionnaire ne peut pas ouvrir /utilisateurs, /parametres, /journal", async ({
    page,
  }) => {
    for (const path of ["/utilisateurs", "/parametres", "/journal", "/utilisateurs/nouveau"]) {
      await page.goto(path);
      await expect(page).toHaveURL(/\/tableau-de-bord$/);
      await expect(
        page
          .getByRole("listitem")
          .filter({ hasText: "Cette page est réservée aux administrateurs." }),
      ).toBeVisible();
    }
  });

  test("l'API refuse les utilisateurs au gestionnaire (403)", async ({ page }) => {
    await page.goto("/compte");
    const response = await page.request.get("/api/backend/users");

    expect(response.status()).toBe(403);
    expect(await response.json()).toMatchObject({
      type: "permission_denied",
      detail: "Vous n'avez pas les droits nécessaires pour cette action.",
    });
  });
});
