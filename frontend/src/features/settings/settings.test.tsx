import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { API } from "@/features/catalog/test-data";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import {
  settingsSchema,
  toApiValue,
  toFormText,
  toFormValues,
  toPatch,
  type SystemSettings,
} from "./schemas";
import { SettingsView } from "./settings-view";

vi.mock("next/navigation", () => import("@/test/next-navigation"));

const SETTINGS: SystemSettings = {
  updated_by: 1,
  company_name: "Comptoir Ennour",
  currency: "MRU",
  abc_threshold_a: "0.800",
  abc_threshold_b: "0.950",
  xyz_threshold_x: "0.50",
  xyz_threshold_y: "1.00",
  classification_months: 12,
  service_level_a: "0.980",
  service_level_b: "0.950",
  service_level_c: "0.900",
  ordering_cost: "500.00",
  holding_cost_rate: "0.200",
  purchase_budget: null,
  forecast_horizon_weeks: 4,
  simulation_months: 6,
  anomaly_zscore_threshold: "3.50",
  anomaly_burst_count: 5,
  anomaly_burst_window_minutes: 60,
  working_days: [1, 2, 3, 4, 5],
  working_hours_start: "08:00:00",
  working_hours_end: "18:00:00",
  anomaly_medium_threshold: "0.400",
  anomaly_high_threshold: "0.700",
  ensemble_weight_rules: "0.500",
  ensemble_weight_iforest: "0.300",
  ensemble_weight_lof: "0.200",
  iforest_contamination: "0.020",
  nightly_analytics_enabled: true,
  updated_at: "2026-12-24T10:00:00Z",
};

let patches: Record<string, unknown>[] = [];

beforeEach(() => {
  patches = [];
  server.use(
    http.get(`${API}/settings`, () => HttpResponse.json(SETTINGS)),
    http.patch(`${API}/settings`, async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      patches.push(body);
      return HttpResponse.json({ ...SETTINGS, ...body, updated_at: "2026-12-25T09:00:00Z" });
    }),
  );
});

describe("settings conversions", () => {
  it("types shares as percentages and decimals in French", () => {
    expect(toFormText("abc_threshold_a", "0.800")).toBe("80");
    expect(toFormText("service_level_a", "0.975")).toBe("97,5");
    expect(toFormText("anomaly_zscore_threshold", "3.50")).toBe("3,5");
    expect(toFormText("purchase_budget", null)).toBe("");
    expect(toApiValue("abc_threshold_a", "72,5")).toBe("0.725");
    expect(toApiValue("ordering_cost", "1 250")).toBe("1250.00");
    expect(toApiValue("classification_months", "18")).toBe(18);
    expect(toApiValue("purchase_budget", "")).toBeNull();
  });

  it("sends only what changed, in the API's units", () => {
    const values = { ...toFormValues(SETTINGS), abc_threshold_a: "70", currency: "eur" };
    expect(toPatch(values, { abc_threshold_a: true, currency: true })).toEqual({
      abc_threshold_a: "0.700",
      currency: "EUR",
    });
  });

  it("checks the same rules as the API", () => {
    const base = toFormValues(SETTINGS);
    const issues = (values: object) =>
      settingsSchema
        .safeParse({ ...base, ...values })
        .error?.issues.map((issue) => [issue.path.join("."), issue.message]);
    expect(issues({})).toBeUndefined();
    expect(issues({ abc_threshold_a: "96" })).toEqual([
      ["abc_threshold_a", "Le seuil A doit être inférieur au seuil B."],
    ]);
    expect(issues({ ensemble_weight_lof: "30" })).toEqual([
      ["ensemble_weight_rules", "La somme des trois poids doit être égale à 100 %."],
    ]);
    expect(issues({ working_hours_start: "19:00" })).toEqual([
      ["working_hours_start", "Le début des heures ouvrées doit précéder la fin."],
    ]);
    expect(issues({ working_days: [] })).toEqual([
      ["working_days", "Choisissez au moins un jour ouvré."],
    ]);
    expect(issues({ classification_months: "2,5" })).toEqual([
      ["classification_months", "Saisissez un nombre entier."],
    ]);
  });
});

describe("SettingsView", () => {
  it("shows every group with the values in the units of the screen", async () => {
    renderWithProviders(<SettingsView />);

    expect(await screen.findByLabelText("Seuil de la classe A")).toHaveValue("80");
    for (const title of [
      "Entreprise",
      "Stock et alertes",
      "Jours ouvrés",
      "Classification ABC/XYZ",
      "Prévisions",
      "Réapprovisionnement",
      "Anomalies",
      "Analyse nocturne",
    ]) {
      expect(screen.getByRole("heading", { name: title })).toBeInTheDocument();
    }
    expect(screen.getByLabelText("Nom de l'entreprise")).toHaveValue("Comptoir Ennour");
    expect(screen.getByLabelText("Début de journée")).toHaveValue("08:00");
    expect(screen.getByRole("button", { name: "Samedi" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByRole("switch", { name: /Analyser chaque nuit/ })).toBeChecked();
    // Nothing to save until something changes.
    expect(screen.queryByRole("button", { name: "Enregistrer les paramètres" })).toBeNull();
  });

  it("saves only the changed fields", async () => {
    const user = userEvent.setup();
    renderWithProviders(<SettingsView />);

    const field = await screen.findByLabelText("Seuil de la classe A");
    await user.clear(field);
    await user.type(field, "70");
    await user.click(screen.getByRole("button", { name: "Samedi" }));
    await user.click(screen.getByRole("button", { name: "Enregistrer les paramètres" }));

    await waitFor(() =>
      expect(patches).toEqual([{ abc_threshold_a: "0.700", working_days: [1, 2, 3, 4, 5, 6] }]),
    );
    expect(await screen.findByLabelText("Seuil de la classe A")).toHaveValue("70");
  });

  it("refuses inconsistent values before sending them", async () => {
    const user = userEvent.setup();
    renderWithProviders(<SettingsView />);

    const weight = await screen.findByLabelText("Poids de LOF");
    await user.clear(weight);
    await user.type(weight, "30");
    await user.click(screen.getByRole("button", { name: "Enregistrer les paramètres" }));

    expect(
      await screen.findByText("La somme des trois poids doit être égale à 100 %."),
    ).toBeInTheDocument();
    expect(patches).toEqual([]);
  });

  it("shows the API's message under its field", async () => {
    server.use(
      http.patch(`${API}/settings`, () =>
        HttpResponse.json(
          {
            type: "validation_error",
            detail: "Données invalides.",
            errors: { currency: ["Devise inconnue."] },
          },
          { status: 400 },
        ),
      ),
    );
    const user = userEvent.setup();
    renderWithProviders(<SettingsView />);

    const currency = await screen.findByLabelText("Devise");
    await user.clear(currency);
    await user.type(currency, "XYZ");
    await user.click(screen.getByRole("button", { name: "Enregistrer les paramètres" }));

    expect(await screen.findByText("Devise inconnue.")).toBeInTheDocument();
  });
});
