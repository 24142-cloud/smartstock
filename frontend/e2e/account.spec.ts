import { expect, formAlert, signIn, STORAGE, test } from "./fixtures";

test("modifier son téléphone et son mot de passe", async ({ page, browser, baseURL, problems }) => {
  // A fresh account, so the demo passwords never change.
  const email = `compte.${Date.now()}@smartstock.mr`;
  const admin = await browser.newContext({
    storageState: STORAGE.admin,
    extraHTTPHeaders: { Origin: baseURL!, "X-Forwarded-For": "10.251.0.1" },
  });
  const created = await admin.request.post("/api/backend/users", {
    data: {
      email,
      first_name: "Brahim",
      last_name: "Salem",
      role: "MANAGER",
      password: "Premier-secret-2026",
    },
  });
  expect(created.status()).toBe(201);
  await admin.close();

  await signIn(page, email, "Premier-secret-2026");
  await expect(page).toHaveURL(/\/tableau-de-bord$/);
  await page.goto("/compte");

  await page.getByLabel("Téléphone").fill("+222 22 33 44 55");
  await page.getByRole("button", { name: "Enregistrer le profil" }).click();
  await expect(page.getByText("Profil enregistré")).toBeVisible();
  await page.reload();
  await expect(page.getByLabel("Téléphone")).toHaveValue("+22222334455");

  await page.getByLabel("Mot de passe actuel").fill("Premier-secret-2026");
  await page.getByLabel("Nouveau mot de passe").fill("Second-secret-2027");
  await page.getByLabel("Confirmer le mot de passe").fill("Second-secret-2027");
  await page.getByRole("button", { name: "Changer le mot de passe" }).click();
  await expect(page.getByText("Mot de passe modifié")).toBeVisible();

  // This session stays signed in (the BFF signed it in again).
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "Mon compte" })).toBeVisible();

  await page.getByRole("button", { name: "Menu de Brahim Salem" }).click();
  await page.getByRole("menuitem", { name: "Se déconnecter" }).click();
  await expect(page).toHaveURL(/\/connexion$/);
  await signIn(page, email, "Premier-secret-2026");
  await expect(formAlert(page)).toHaveText("Email ou mot de passe incorrect.");
  await signIn(page, email, "Second-secret-2027");
  await expect(page).toHaveURL(/\/tableau-de-bord$/);
  expect(problems).toEqual([]);
});
