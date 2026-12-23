import { defineConfig, devices } from "@playwright/test";

const PORT = Number(process.env.PORT ?? 3000);
const baseURL = process.env.E2E_BASE_URL ?? `http://localhost:${PORT}`;
const isCI = Boolean(process.env.CI);

/**
 * Full suite on Chromium; the smoke suite (e2e/smoke.spec.ts) also on Firefox and WebKit
 * (cahier §7 browser compatibility at a reasonable CI cost). Runs against the real API
 * with the demo accounts of `python manage.py create_demo_accounts`.
 */
export default defineConfig({
  testDir: "./e2e",
  // e2e/design needs `next dev` (/design is development-only): see playwright.design.config.ts.
  testIgnore: "design/**",
  fullyParallel: true,
  forbidOnly: isCI,
  retries: isCI ? 2 : 0,
  workers: isCI ? 1 : undefined,
  reporter: isCI ? [["github"], ["html", { open: "never" }]] : [["list"]],
  use: {
    baseURL,
    locale: "fr-FR",
    timezoneId: "Africa/Nouakchott",
    trace: "on-first-retry",
    screenshot: "only-on-failure",
  },
  projects: [
    // Signs the demo admin and gestionnaire in once; their sessions are reused.
    { name: "setup", testMatch: "auth.setup.ts" },
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
      dependencies: ["setup"],
    },
    {
      name: "firefox",
      use: { ...devices["Desktop Firefox"] },
      testMatch: "smoke.spec.ts",
    },
    {
      name: "webkit",
      use: { ...devices["Desktop Safari"] },
      testMatch: "smoke.spec.ts",
    },
  ],
  // Runs against the production build; set E2E_BASE_URL to test a server already running.
  webServer: process.env.E2E_BASE_URL
    ? undefined
    : {
        command: "npm run start",
        // The suite talks to the real Django API (BACKEND_URL, default http://localhost:8000)
        // over plain http://localhost: the session cookies cannot be Secure there.
        env: { PORT: String(PORT), AUTH_COOKIE_SECURE: "false" },
        url: baseURL,
        reuseExistingServer: !isCI,
        timeout: 120_000,
      },
});
