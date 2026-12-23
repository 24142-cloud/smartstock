import AxeBuilder from "@axe-core/playwright";
import { test as base, expect, type Page } from "@playwright/test";

/** Demo accounts created by `python manage.py create_demo_accounts` (password: DEMO_PASSWORD). */
export const ACCOUNTS = {
  admin: { email: "admin@smartstock.mr", name: "Mariem Sidi" },
  manager: { email: "gestionnaire@smartstock.mr", name: "Ahmed Vall" },
} as const;
export const DEMO_PASSWORD = process.env.DEMO_PASSWORD ?? "SmartStock-Demo-2026";

/** Sessions saved by e2e/auth.setup.ts, so most tests do not sign in again. */
export const STORAGE = {
  admin: "e2e/.auth/admin.json",
  manager: "e2e/.auth/manager.json",
} as const;

/** A different client address per test (X-Forwarded-For), like real visitors: the login
 * limit (5 / minute / IP) then applies per test, not to the whole suite. */
function randomIp(): string {
  const byte = () => Math.floor(Math.random() * 254) + 1;
  return `10.${byte()}.${byte()}.${byte()}`;
}

type Fixtures = {
  /** Console errors, page errors and failed requests seen during the test. */
  problems: string[];
};

export const test = base.extend<Fixtures>({
  extraHTTPHeaders: async ({}, provide) => {
    await provide({ "X-Forwarded-For": randomIp() });
  },
  problems: async ({ page }, provide) => {
    const problems: string[] = [];
    page.on("console", (message) => {
      // The browser logs every 4xx answer; the scenarios check those on purpose (wrong
      // password, address already used). Server errors are caught below.
      const expected = /Failed to load resource: .* status of 4\d\d/.test(message.text());
      if (message.type() === "error" && !expected) problems.push(`console: ${message.text()}`);
    });
    page.on("pageerror", (error) => problems.push(`page: ${error.message}`));
    page.on("response", (response) => {
      // 401 / 403 answers are part of the scenarios that check them.
      if (response.status() >= 500) problems.push(`HTTP ${response.status()} ${response.url()}`);
    });
    await provide(problems);
  },
});

export { expect };

/** Signs in through the real form and waits for the landing page. */
export async function signIn(page: Page, email: string, password = DEMO_PASSWORD) {
  await page.goto("/connexion");
  await page.getByLabel("Adresse email").fill(email);
  await page.getByLabel("Mot de passe", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Se connecter" }).click();
}

/** The form-level message of a form (not Next.js's route announcer, also an alert). */
export function formAlert(page: Page) {
  return page.locator("form").getByRole("alert");
}

/** WCAG 2.1 AA check of the current page. */
export async function expectAccessible(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  expect(results.violations).toEqual([]);
}
