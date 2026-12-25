import type { AnalyticsRun, Classification, ClassificationMatrix, MatrixCell, Pareto } from "./api";

const ADVICE: Record<string, string> = {
  AX: "Commandes régulières et fréquentes, contrôle serré, stock de sécurité réduit.",
  BY: "Point de commande révisé chaque mois, stock de sécurité modéré.",
};

function cell(
  abc: "A" | "B" | "C",
  xyz: "X" | "Y" | "Z",
  count: number,
  share: string,
): MatrixCell {
  const key = `${abc}${xyz}`;
  return {
    abc_class: abc,
    xyz_class: xyz,
    product_count: count,
    consumption_value: "0",
    value_share: share,
    needs_attention: ["AY", "AZ", "BZ"].includes(key),
    advice: ADVICE[key] ?? `Conseil ${key}.`,
  };
}

export const MATRIX: ClassificationMatrix = {
  run_id: 7,
  finished_at: "2026-12-25T02:00:40Z",
  period_start: "2025-12-01",
  period_end: "2026-11-30",
  total_value: "1000000.00",
  product_count: 5,
  explanations: [
    "Classe A : 2 produits (40,0 %) représentent 80,0 % de la valeur consommée.",
    "Classe B : 1 produit (20,0 %) représente 15,0 % de la valeur consommée.",
  ],
  cells: [
    cell("A", "X", 2, "0.8000"),
    cell("A", "Y", 0, "0"),
    cell("A", "Z", 0, "0"),
    cell("B", "X", 0, "0"),
    cell("B", "Y", 1, "0.1500"),
    cell("B", "Z", 0, "0"),
    cell("C", "X", 1, "0.0400"),
    cell("C", "Y", 0, "0"),
    cell("C", "Z", 1, "0.0100"),
  ],
};

export const EMPTY_MATRIX: ClassificationMatrix = {
  ...MATRIX,
  run_id: null,
  finished_at: null,
  period_start: null,
  period_end: null,
  product_count: 0,
  explanations: [],
  cells: MATRIX.cells.map((item) => ({ ...item, product_count: 0, value_share: "0" })),
};

export const PARETO: Pareto = {
  run_id: 7,
  total_value: "1000000.00",
  threshold_a: 0.8,
  threshold_b: 0.95,
  points: [],
};

export const CLASSIFICATION: Classification = {
  id: 31,
  run_id: 7,
  run_finished_at: "2026-12-25T02:00:40Z",
  product: {
    id: 3,
    reference: "ALI-012",
    name: "Dattes Deglet Nour, carton de 5 kg",
    category: "Alimentation",
    unit_price: "1250.00",
  },
  abc_class: "B",
  xyz_class: "Y",
  cell: "BY",
  demand_profile: "ERRATIC",
  demand_profile_display: "Erratique",
  demand_qty: 120,
  consumption_value: "150000.00",
  value_share: "0.1500",
  cumulative_share: "0.9500",
  cv: "0.7200",
  adi: "1.0000",
  cv2: "0.5184",
  previous_abc_class: "A",
  previous_xyz_class: "Y",
  previous_cell: "AY",
  class_changed: true,
  needs_attention: false,
  explanation: "Classe B : 15,0 % de la valeur consommée.",
  advice: ADVICE.BY ?? "",
  period_start: "2025-12-01",
  period_end: "2026-11-30",
};

export const SUCCESS_RUN: AnalyticsRun = {
  id: 7,
  module: "ALL",
  module_display: "Toutes les analyses",
  status: "SUCCESS",
  status_display: "Terminée",
  triggered_by: null,
  created_at: "2026-12-25T02:00:00Z",
  started_at: "2026-12-25T02:00:01Z",
  finished_at: "2026-12-25T02:00:40Z",
  duration_seconds: 39,
  parameters: {},
  summary: {},
  summary_text: "5 produits classés : 2 A, 1 B, 2 C.",
  explanations: MATRIX.explanations,
  error: "",
  steps: [],
};

export const QUEUED_RUN: AnalyticsRun = {
  ...SUCCESS_RUN,
  id: 8,
  module: "ABC_XYZ",
  module_display: "Classification ABC/XYZ",
  status: "QUEUED",
  status_display: "En attente",
  triggered_by: { id: 1, full_name: "Mariem Sidi" },
  created_at: "2026-12-25T10:00:00Z",
  started_at: null,
  finished_at: null,
  duration_seconds: null,
  summary_text: "",
  explanations: [],
};
