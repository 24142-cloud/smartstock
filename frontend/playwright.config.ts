import { defineConfig, devices } from "@playwright/test";

// Not 3000: a `next dev` running there talks to the development API and its data.
const PORT = Number(process.env.PORT ?? 3300);
const baseURL = process.env.E2E_BASE_URL ?? `http://localhost:${PORT}`;
const isCI = Boolean(process.env.CI);
/**
 * The API the suite writes to. Locally: the compose service `backend-e2e` (port 8001,
 * database `smartstock_e2e`), started below, so tests never write into the development
 * database. CI sets E2E_API_URL to the API it starts on its own throw-away database.
 */
const apiURL = process.env.E2E_API_URL ?? "http://localhost:8001";
const startOwnApi = !process.env.E2E_API_URL;

/**
 * Full suite on Chromium; the smoke suite (e2e/smoke.spec.ts) also on Firefox and WebKit
 * (cahier §7 browser compatibility at a reasonable CI cost). Runs against the real API
 * — its own instance and database, never the development one — with the demo accounts.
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
    // No transitions or animations (globals.css honours reduced motion): axe must never
    // read a color halfway through a theme switch or a fade-in.
    reducedMotion: "reduce",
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
  webServer: [
    ...(startOwnApi
      ? [
          {
            // Creates and migrates smartstock_e2e if needed, serves it on :8001, and starts
            // the Celery worker that runs the analytics launched by the tests.
            command: "docker compose --profile e2e up backend-e2e worker-e2e",
            cwd: "..",
            url: `${apiURL}/api/v1/health/`,
            reuseExistingServer: true,
            timeout: 180_000,
          },
        ]
      : []),
    ...(process.env.E2E_BASE_URL
      ? []
      : [
          {
            command: "npm run start",
            // Plain http://localhost: the session cookies cannot be Secure there.
            env: {
              PORT: String(PORT),
              AUTH_COOKIE_SECURE: "false",
              BACKEND_URL: apiURL,
              // The origin every BFF write is checked against: this test server's own.
              APP_URL: baseURL,
            },
            url: baseURL,
            reuseExistingServer: !isCI,
            timeout: 120_000,
          },
        ]),
  ],
});
