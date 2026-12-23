import { expect, STORAGE, test } from "./fixtures";

test.use({ storageState: STORAGE.admin });

test("l'administrateur crée un gestionnaire et le désactive", async ({ page, problems }) => {
  const stamp = Date.now();
  const email = `khadija.${stamp}@smartstock.mr`;

  await page.goto("/utilisateurs");
  await page.getByRole("link", { name: "Nouvel utilisateur" }).first().click();
  await expect(page.getByRole("heading", { level: 1, name: "Nouvel utilisateur" })).toBeVisible();

  // The API's own message lands on the email field (address already used).
  await page.getByLabel("Prénom").fill("Khadija");
  await page.getByRole("textbox", { name: /^Nom/ }).fill("Ely");
  await page.getByLabel("Adresse email").fill("admin@smartstock.mr");
  await page.getByLabel("Téléphone").fill("+222 46 12 34 56");
  await page.getByLabel("Mot de passe initial").fill("Mot-de-passe-solide-2027");
  await page.getByRole("button", { name: "Créer l'utilisateur" }).click();
  await expect(page.getByText("Un compte utilise déjà cette adresse email.")).toBeVisible();

  await page.getByLabel("Adresse email").fill(email);
  await page.getByRole("button", { name: "Créer l'utilisateur" }).click();
  await expect(page).toHaveURL(/\/utilisateurs$/);
  await expect(page.getByText("Utilisateur créé")).toBeVisible();

  await page.getByRole("searchbox", { name: "Rechercher un nom ou un email" }).fill(email);
  await expect(page).toHaveURL(/q=/);
  const row = page.getByRole("row").filter({ hasText: email });
  await expect(row).toContainText("Gestionnaire de stock");
  await expect(row).toContainText("Actif");

  await row.getByRole("button", { name: "Actions pour Khadija Ely" }).click();
  await page.getByRole("menuitem", { name: "Désactiver le compte" }).click();
  const dialog = page.getByRole("alertdialog");
  await expect(dialog).toContainText("ses sessions ouvertes sont fermées");
  await dialog.getByRole("button", { name: "Désactiver le compte" }).click();

  await expect(page.getByText("Compte désactivé")).toBeVisible();
  await expect(row).toContainText("Désactivé");

  // The deactivated account can no longer sign in.
  const login = await page.request.post("/api/auth/login", {
    data: { email, password: "Mot-de-passe-solide-2027" },
    headers: { Origin: new URL(page.url()).origin },
  });
  expect(login.status()).toBe(401);

  await row.getByRole("button", { name: "Actions pour Khadija Ely" }).click();
  await page.getByRole("menuitem", { name: "Réactiver le compte" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Réactiver le compte" }).click();
  await expect(row).toContainText("Actif");
  expect(problems).toEqual([]);
});

test("l'administrateur ne peut pas se désactiver lui-même", async ({ page }) => {
  await page.goto("/utilisateurs");
  const me = page.getByRole("row").filter({ hasText: "(vous)" });

  await me.getByRole("button", { name: /Actions pour/ }).click();

  await expect(page.getByRole("menuitem", { name: "Modifier" })).toBeVisible();
  await expect(page.getByRole("menuitem", { name: "Désactiver le compte" })).toHaveCount(0);
});
