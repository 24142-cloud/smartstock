import { z } from "zod";

import { TIME_PATTERN } from "@/components/time-field";
import type { Schemas } from "@/lib/api/client";

export type SystemSettings = Schemas["SystemSettings"];
export type SettingsPatch = Schemas["PatchedSystemSettingsRequest"];

/**
 * How a field is typed in the form: shares as a percentage (`0.800` ↔ « 80 »), decimals in
 * French (`3.50` ↔ « 3,5 »), whole numbers, text.
 */
type Kind = "percent" | "decimal" | "integer" | "money";

/** The editable numeric fields, how they are typed and the decimals the API keeps. */
export const NUMERIC_FIELDS = {
  abc_threshold_a: { kind: "percent", places: 3 },
  abc_threshold_b: { kind: "percent", places: 3 },
  xyz_threshold_x: { kind: "decimal", places: 2 },
  xyz_threshold_y: { kind: "decimal", places: 2 },
  classification_months: { kind: "integer", places: 0 },
  service_level_a: { kind: "percent", places: 3 },
  service_level_b: { kind: "percent", places: 3 },
  service_level_c: { kind: "percent", places: 3 },
  ordering_cost: { kind: "money", places: 2 },
  holding_cost_rate: { kind: "percent", places: 3 },
  purchase_budget: { kind: "money", places: 2 },
  forecast_horizon_weeks: { kind: "integer", places: 0 },
  simulation_months: { kind: "integer", places: 0 },
  anomaly_zscore_threshold: { kind: "decimal", places: 2 },
  anomaly_burst_count: { kind: "integer", places: 0 },
  anomaly_burst_window_minutes: { kind: "integer", places: 0 },
  anomaly_medium_threshold: { kind: "decimal", places: 3 },
  anomaly_high_threshold: { kind: "decimal", places: 3 },
  ensemble_weight_rules: { kind: "percent", places: 3 },
  ensemble_weight_iforest: { kind: "percent", places: 3 },
  ensemble_weight_lof: { kind: "percent", places: 3 },
  iforest_contamination: { kind: "percent", places: 3 },
} as const satisfies Record<string, { kind: Kind; places: number }>;

export type NumericField = keyof typeof NUMERIC_FIELDS;

/** « 3,5 » / « 3.5 » / « 1 200 » → 3.5 / 1200 (`NaN` when it is not a number). */
export function parseFrench(text: string): number {
  const cleaned = text.replace(/[\s\u00a0\u202f]/g, "").replace(",", ".");
  if (!/^-?\d+(\.\d+)?$/.test(cleaned)) return Number.NaN;
  return Number(cleaned);
}

/** The form text of an API value: `0.800` (percent) → « 80 », `3.50` → « 3,5 ». */
export function toFormText(field: NumericField, value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "";
  const { kind } = NUMERIC_FIELDS[field];
  const number = Number(value) * (kind === "percent" ? 100 : 1);
  return String(Number(number.toFixed(kind === "percent" ? 1 : 2))).replace(".", ",");
}

/** The API value of a form text: « 80 » (percent) → `"0.800"`, « 3,5 » → `"3.50"`. */
export function toApiValue(field: NumericField, text: string): string | number | null {
  const { kind, places } = NUMERIC_FIELDS[field];
  if (text.trim() === "") return null;
  const number = parseFrench(text);
  if (kind === "integer") return number;
  return (kind === "percent" ? number / 100 : number).toFixed(places);
}

const required = "Ce champ est obligatoire.";

/** A number typed in French, within [min, max] (in the unit shown: % for a percentage). */
function numberText({
  min,
  max,
  integer = false,
  optional = false,
  minExclusive = false,
}: {
  min: number;
  max?: number;
  integer?: boolean;
  optional?: boolean;
  minExclusive?: boolean;
}) {
  return z.string().superRefine((text, context) => {
    if (text.trim() === "") {
      if (!optional) context.addIssue({ code: "custom", message: required });
      return;
    }
    const value = parseFrench(text);
    const range =
      max === undefined
        ? `Saisissez un nombre ${minExclusive ? "supérieur à" : "d'au moins"} ${String(min).replace(".", ",")}.`
        : `Saisissez un nombre ${minExclusive ? "supérieur à" : "entre"} ${String(min).replace(".", ",")}${minExclusive ? " et jusqu'à" : " et"} ${String(max).replace(".", ",")}.`;
    if (Number.isNaN(value)) {
      context.addIssue({ code: "custom", message: "Saisissez un nombre." });
    } else if (integer && !Number.isInteger(value)) {
      context.addIssue({ code: "custom", message: "Saisissez un nombre entier." });
    } else if ((minExclusive ? value <= min : value < min) || (max !== undefined && value > max)) {
      context.addIssue({ code: "custom", message: range });
    }
  });
}

/** Mirrors the API rules (`apps/core/serializers.py`): ranges, pairs and the weights sum. */
export const settingsSchema = z
  .object({
    company_name: z.string().trim().min(1, required).max(150, "150 caractères au plus."),
    currency: z
      .string()
      .trim()
      .regex(/^[A-Za-z]{3}$/, "Code à 3 lettres, par exemple MRU."),
    abc_threshold_a: numberText({ min: 0, max: 99.9, minExclusive: true }),
    abc_threshold_b: numberText({ min: 0, max: 99.9, minExclusive: true }),
    xyz_threshold_x: numberText({ min: 0, max: 99.99, minExclusive: true }),
    xyz_threshold_y: numberText({ min: 0, max: 99.99, minExclusive: true }),
    classification_months: numberText({ min: 3, max: 36, integer: true }),
    service_level_a: numberText({ min: 49.9, max: 99.9, minExclusive: true }),
    service_level_b: numberText({ min: 49.9, max: 99.9, minExclusive: true }),
    service_level_c: numberText({ min: 49.9, max: 99.9, minExclusive: true }),
    ordering_cost: numberText({ min: 0 }),
    holding_cost_rate: numberText({ min: 0, max: 100, minExclusive: true }),
    purchase_budget: numberText({ min: 0, optional: true, minExclusive: true }),
    forecast_horizon_weeks: numberText({ min: 1, max: 12, integer: true }),
    simulation_months: numberText({ min: 1, max: 18, integer: true }),
    anomaly_zscore_threshold: numberText({ min: 0, max: 99.99, minExclusive: true }),
    anomaly_burst_count: numberText({ min: 2, max: 1000, integer: true }),
    anomaly_burst_window_minutes: numberText({ min: 1, max: 1440, integer: true }),
    anomaly_medium_threshold: numberText({ min: 0, max: 1, minExclusive: true }),
    anomaly_high_threshold: numberText({ min: 0, max: 1, minExclusive: true }),
    ensemble_weight_rules: numberText({ min: 0, max: 100 }),
    ensemble_weight_iforest: numberText({ min: 0, max: 100 }),
    ensemble_weight_lof: numberText({ min: 0, max: 100 }),
    iforest_contamination: numberText({ min: 0, max: 50, minExclusive: true }),
    working_days: z
      .array(z.number().int().min(1).max(7))
      .min(1, "Choisissez au moins un jour ouvré."),
    working_hours_start: z
      .string()
      .regex(TIME_PATTERN, "Heure au format HH:MM, par exemple 08:00."),
    working_hours_end: z.string().regex(TIME_PATTERN, "Heure au format HH:MM, par exemple 18:00."),
    nightly_analytics_enabled: z.boolean(),
  })
  .superRefine((values, context) => {
    const pair = (low: NumericField, high: NumericField, message: string) => {
      const a = parseFrench(values[low]);
      const b = parseFrench(values[high]);
      if (!Number.isNaN(a) && !Number.isNaN(b) && a >= b) {
        context.addIssue({ code: "custom", path: [low], message });
      }
    };
    pair("abc_threshold_a", "abc_threshold_b", "Le seuil A doit être inférieur au seuil B.");
    pair("xyz_threshold_x", "xyz_threshold_y", "Le seuil X doit être inférieur au seuil Y.");
    pair(
      "anomaly_medium_threshold",
      "anomaly_high_threshold",
      "Le seuil de risque moyen doit être inférieur au seuil élevé.",
    );
    if (
      TIME_PATTERN.test(values.working_hours_start) &&
      TIME_PATTERN.test(values.working_hours_end) &&
      values.working_hours_start >= values.working_hours_end
    ) {
      context.addIssue({
        code: "custom",
        path: ["working_hours_start"],
        message: "Le début des heures ouvrées doit précéder la fin.",
      });
    }
    const weights = (
      ["ensemble_weight_rules", "ensemble_weight_iforest", "ensemble_weight_lof"] as const
    ).map((name) => parseFrench(values[name]));
    if (weights.every((weight) => !Number.isNaN(weight))) {
      const total = weights.reduce((sum, weight) => sum + weight, 0);
      if (Math.abs(total - 100) > 0.001) {
        context.addIssue({
          code: "custom",
          path: ["ensemble_weight_rules"],
          message: "La somme des trois poids doit être égale à 100 %.",
        });
      }
    }
  });

export type SettingsValues = z.infer<typeof settingsSchema>;

/** « 08:00:00 » → « 08:00 ». */
const hhmm = (value: string | undefined) => (value ?? "").slice(0, 5);

export function toFormValues(settings: SystemSettings): SettingsValues {
  const numeric = Object.fromEntries(
    (Object.keys(NUMERIC_FIELDS) as NumericField[]).map((field) => [
      field,
      toFormText(field, settings[field]),
    ]),
  ) as Record<NumericField, string>;
  return {
    ...numeric,
    company_name: settings.company_name ?? "",
    currency: settings.currency ?? "",
    working_days: [...(settings.working_days ?? [])].sort(),
    working_hours_start: hhmm(settings.working_hours_start),
    working_hours_end: hhmm(settings.working_hours_end),
    nightly_analytics_enabled: settings.nightly_analytics_enabled ?? true,
  };
}

/** The PATCH body: only the fields the user changed, in the API's units. */
export function toPatch(
  values: SettingsValues,
  dirty: Partial<Record<keyof SettingsValues, unknown>>,
): SettingsPatch {
  const body: Record<string, unknown> = {};
  for (const key of Object.keys(dirty) as (keyof SettingsValues)[]) {
    if (!dirty[key]) continue;
    if (key in NUMERIC_FIELDS) {
      body[key] = toApiValue(key as NumericField, values[key] as string);
    } else if (key === "currency") {
      body[key] = values.currency.toUpperCase();
    } else {
      body[key] = values[key];
    }
  }
  return body as SettingsPatch;
}
