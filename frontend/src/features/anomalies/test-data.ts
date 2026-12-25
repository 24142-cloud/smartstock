import type { Anomaly, AnomalyDetail } from "./api";

/** A late-evening exit, entered by the gestionnaire (the shape analytics/anomalies/ returns). */
export const ANOMALY: Anomaly = {
  id: 31,
  run_id: 12,
  product: { id: 12, reference: "ALI-012", name: "Dattes Deglet Nour, carton de 5 kg" },
  movement: {
    id: 9045,
    movement_type: "OUT",
    reason: "SALE",
    quantity: 40,
    quantity_after: 18,
    occurred_at: "2026-12-21T22:14:00Z",
  },
  user: { id: 2, full_name: "Ahmed Vall" },
  kind: "LARGE_OUT",
  kind_display: "Sortie anormalement élevée",
  score: "0.8600",
  risk_level: "HIGH",
  risk_level_display: "Élevé",
  explanation:
    "Sortie de 40 unités le 21/12/2026 à 22:14, soit 13,3 fois la sortie habituelle de ce produit (3 unités).",
  contributing_factors: [
    {
      source: "rule",
      name: "LARGE_OUT",
      label: "Score robuste de la quantité",
      value: 24.9,
      threshold: 3.5,
    },
    { source: "rule", name: "OFF_HOURS", label: "Heure", value: "22:14" },
    {
      source: "isolation_forest",
      name: "qty_ratio",
      label: "Quantité / médiane du produit",
      value: 13.3,
    },
  ],
  occurred_at: "2026-12-21T22:14:00Z",
  detected_at: "2026-12-22T02:03:00Z",
  status: "NEW",
  status_display: "Nouvelle",
  review_comment: "",
  reviewed_by: null,
  reviewed_at: null,
};

export const ANOMALY_DETAIL: AnomalyDetail = { ...ANOMALY, related_movements: [] };
