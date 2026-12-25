import AxeBuilder from "@axe-core/playwright";
import { test as base, expect, type APIRequestContext, type Page } from "@playwright/test";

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
    // The address tells where it happened: a minified React error says nothing else.
    page.on("pageerror", (error) => problems.push(`page: ${error.message} (${page.url()})`));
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

/**
 * WCAG 2.1 AA check of the current page, once its colors are final: the theme switch
 * and the dialog fade-ins are transitions, and axe would read their in-between colors.
 * `within` limits it to one element: an open modal, whose page behind is inert and
 * dimmed by the overlay.
 */
export async function expectAccessible(page: Page, within?: string) {
  await page.evaluate(() =>
    Promise.all(
      document
        .getAnimations()
        // Loading spinners and skeleton pulses never end.
        .filter((animation) => animation.effect?.getComputedTiming().iterations !== Infinity)
        .map((animation) => animation.finished.catch(() => undefined)),
    ),
  );
  const builder = new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]);
  const results = await (within ? builder.include(within) : builder).analyze();
  expect(results.violations).toEqual([]);
}

/** What a test creates through the API (BFF): `{ id, name, ... }`. */
export type Created = { id: number; name: string; [field: string]: unknown };

/**
 * Creates an object through the BFF as the signed-in user of `request` (its `Origin` is
 * checked on every write) and returns the API's answer.
 */
export async function apiCreate(
  request: APIRequestContext,
  baseURL: string,
  path: string,
  data: Record<string, unknown>,
): Promise<Created> {
  const response = await request.post(`/api/backend/${path}`, {
    data,
    headers: { Origin: new URL(baseURL).origin },
  });
  expect(response.status(), await response.text()).toBe(201);
  return (await response.json()) as Created;
}

/** A category, a supplier and a product of them, with names unique to the test. */
export async function createCatalog(request: APIRequestContext, baseURL: string, tag: string) {
  const category = await apiCreate(request, baseURL, "categories", { name: `Boissons ${tag}` });
  const supplier = await apiCreate(request, baseURL, "suppliers", {
    name: `Sahel Distribution ${tag}`,
    contact_person: "Sidi Mohamed",
    phone: "+22236112233",
    lead_time_days: 6,
  });
  const product = await apiCreate(request, baseURL, "products", {
    name: `Eau minérale 1,5 L ${tag}`,
    reference: `BOI-${tag}`,
    category: category.id,
    supplier: supplier.id,
    unit_price: "180.00",
    min_threshold: 20,
  });
  return { category, supplier, product };
}

/** A short tag unique to this run and test, for names and references. */
export function uniqueTag(): string {
  return `${Date.now().toString(36)}${Math.floor(Math.random() * 1296).toString(36)}`.toUpperCase();
}

/**
 * Makes sure the E2E database has a finished ABC/XYZ classification (launched as the admin
 * of `request` when there is none yet; a run already active answers 409 and is waited for).
 */
export async function ensureClassification(request: APIRequestContext, baseURL: string) {
  const matrix = async () =>
    (await (await request.get("/api/backend/analytics/classifications/matrix")).json()) as {
      run_id: number | null;
    };
  if ((await matrix()).run_id !== null) return;
  const response = await request.post("/api/backend/analytics/runs", {
    data: { module: "ABC_XYZ" },
    headers: { Origin: new URL(baseURL).origin },
  });
  expect([202, 409], await response.text()).toContain(response.status());
  await expect
    .poll(async () => (await matrix()).run_id, { timeout: 90_000, intervals: [1_000] })
    .not.toBeNull();
}

/**
 * Makes sure the latest forecast run has forecast products (the E2E database may start
 * without any run, or with one made before its sales history existed).
 */
export async function ensureForecasts(request: APIRequestContext, baseURL: string) {
  const summary = async () =>
    (await (await request.get("/api/backend/analytics/forecasts/summary")).json()) as {
      run_id: number | null;
      products: number;
    };
  if ((await summary()).products > 0) return;
  const response = await request.post("/api/backend/analytics/runs", {
    data: { module: "FORECAST" },
    headers: { Origin: new URL(baseURL).origin },
  });
  expect([202, 409], await response.text()).toContain(response.status());
  await expect
    .poll(async () => (await summary()).products, { timeout: 150_000, intervals: [2_000] })
    .toBeGreaterThan(0);
}

/** The id of a product that has a forecast in the latest run. */
export async function forecastProductId(request: APIRequestContext): Promise<number> {
  const response = await request.get("/api/backend/analytics/forecasts/overview?page_size=1");
  const body = (await response.json()) as { results: { product: { id: number } }[] };
  const first = body.results[0];
  expect(first, "aucune prévision").toBeDefined();
  return first!.product.id;
}

/** The history products of create_e2e_history (two suppliers, one high priority). */
export const HISTORY = {
  tea: "Thé vert Gunpowder, carton de 24 × 500 g",
  sugar: "Sucre en morceaux, carton de 10 kg",
  batteries: "Piles alcalines AA, boîte de 40",
  milk: "Lait en poudre, boîte de 2,5 kg",
} as const;

/**
 * Launches a run of `module` as the admin of `request` (a run of the module already active
 * answers 409: it is waited for, then launched again) and waits until it succeeds.
 */
export async function launchRun(
  request: APIRequestContext,
  baseURL: string,
  module: "ABC_XYZ" | "FORECAST" | "REPLENISHMENT" | "ANOMALIES",
  timeout = 180_000,
): Promise<number> {
  let id: number | null = null;
  await expect
    .poll(
      async () => {
        const response = await request.post("/api/backend/analytics/runs", {
          data: { module },
          headers: { Origin: new URL(baseURL).origin },
        });
        expect([202, 409], await response.text()).toContain(response.status());
        if (response.status() === 202) id = ((await response.json()) as { id: number }).id;
        return id;
      },
      { timeout, intervals: [2_000] },
    )
    .not.toBeNull();
  await expect
    .poll(
      async () => {
        const run = (await (await request.get(`/api/backend/analytics/runs/${id}`)).json()) as {
          status: string;
        };
        expect(run.status).not.toBe("FAILED");
        return run.status;
      },
      { timeout, intervals: [2_000] },
    )
    .toBe("SUCCESS");
  return id!;
}

/** Makes sure the latest forecast run covers the four history products. */
export async function ensureHistoryForecasts(request: APIRequestContext, baseURL: string) {
  const response = await request.get(
    "/api/backend/analytics/forecasts/overview?search=E2E-HIST&page_size=10",
  );
  const body = response.ok() ? ((await response.json()) as { count: number }) : { count: 0 };
  if (body.count >= Object.keys(HISTORY).length) return;
  await launchRun(request, baseURL, "FORECAST");
}

/** A new replenishment run (forecasts first if needed): every recommendation is open. */
export async function launchReplenishment(request: APIRequestContext, baseURL: string) {
  await ensureHistoryForecasts(request, baseURL);
  return launchRun(request, baseURL, "REPLENISHMENT");
}

/** Makes sure open recommendations exist (a new run when none is left). */
export async function ensureReplenishment(request: APIRequestContext, baseURL: string) {
  const summary = (await (
    await request.get("/api/backend/analytics/recommendations/summary")
  ).json()) as { open_count: number };
  if (summary.open_count > 0) return;
  await launchReplenishment(request, baseURL);
}

/**
 * A new product with a burst the detection is sure to flag (6 exits of 1 unit by the same
 * user within a few minutes, whatever the time of day), then a detection run as the admin
 * of `request`. Returns the product and the id of its new BURST anomaly.
 */
export async function createBurstAnomaly(request: APIRequestContext, baseURL: string) {
  const tag = uniqueTag();
  const { product, supplier } = await createCatalog(request, baseURL, tag);
  await apiCreate(request, baseURL, "movements", {
    product: product.id,
    movement_type: "IN",
    quantity: 100,
    supplier: supplier.id,
  });
  for (let index = 0; index < 6; index += 1) {
    await apiCreate(request, baseURL, "movements", {
      product: product.id,
      movement_type: "OUT",
      reason: "SALE",
      quantity: 1,
    });
  }
  await launchRun(request, baseURL, "ANOMALIES");
  const response = await request.get(
    `/api/backend/analytics/anomalies?product=${product.id}&kind=BURST`,
  );
  const body = (await response.json()) as { results: { id: number }[] };
  expect(body.results, "aucune rafale détectée").toHaveLength(1);
  return { product, anomalyId: body.results[0]!.id };
}
