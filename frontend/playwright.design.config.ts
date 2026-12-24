import { defineConfig, devices } from "@playwright/test";

const PORT = Number(process.env.DESIGN_PORT ?? 3100);
const isCI = Boolean(process.env.CI);

/**
 * /design exists only in development: this suite runs against `next dev`.
 * It checks accessibility and keyboard use, and writes the review screenshots to
 * docs/screenshots/design/.
 */
export default defineConfig({
  testDir: "./e2e/design",
  fullyParallel: false,
  forbidOnly: isCI,
  retries: isCI ? 1 : 0,
  workers: 1,
  timeout: 90_000,
  reporter: isCI ? [["github"], ["list"]] : [["list"]],
  use: {
    baseURL: `http://localhost:${PORT}`,
    locale: "fr-FR",
    timezoneId: "Africa/Nouakchott",
    // No transitions or animations (globals.css honours reduced motion): axe must never
    // read a color halfway through a theme switch or a fade-in.
    reducedMotion: "reduce",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `npx next dev --port ${PORT}`,
    url: `http://localhost:${PORT}/design`,
    reuseExistingServer: !isCI,
    timeout: 180_000,
  },
});
