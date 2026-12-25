import type { BadgeTone } from "@/components/status-badge";
import { formatNumber, formatOneDecimal } from "@/lib/format";
import { cn } from "@/lib/utils";

import type { AnomalyKind, AnomalyStatus, ContributingFactor } from "./api";

/** Each kind with the plain-French rule behind it (tooltips, filters, detail page). */
export const ANOMALY_KINDS: Record<AnomalyKind, { label: string; rule: string }> = {
  LARGE_OUT: {
    label: "Sortie anormalement élevée",
    rule: "Une sortie très au-dessus des sorties habituelles du produit : score robuste (médiane et écart absolu médian des 12 derniers mois) au-delà du seuil, et au moins 3 fois la sortie habituelle.",
  },
  BURST: {
    label: "Rafale de mouvements",
    rule: "Au moins 5 mouvements du même produit par la même personne en moins d'une heure.",
  },
  SUDDEN_VARIATION: {
    label: "Variation soudaine",
    rule: "Une journée de sorties très au-dessus de la demande journalière habituelle du produit, et plus chargée que tous les jours des 12 mois précédents.",
  },
  STOCK_INCONSISTENCY: {
    label: "Stock incohérent",
    rule: "Le stock enregistré ne correspond pas au stock recalculé à partir des mouvements.",
  },
  LARGE_ADJUSTMENT: {
    label: "Ajustement important",
    rule: "Un ajustement d'au moins 5 unités qui corrige au moins 20 % du stock.",
  },
  FREQUENT_ADJUSTMENTS: {
    label: "Ajustements répétés",
    rule: "Au moins 3 ajustements du même produit en 24 heures.",
  },
  LOSS_SPIKE: {
    label: "Pic de pertes",
    rule: "Une perte très au-dessus des sorties habituelles du produit (même calcul que pour une sortie élevée).",
  },
  OFF_HOURS: {
    label: "Hors heures ouvrées",
    rule: "Un mouvement daté d'un jour non ouvré ou en dehors des heures ouvrées fixées dans les paramètres.",
  },
  ML_OUTLIER: {
    label: "Mouvement inhabituel",
    rule: "Aucune règle ne s'applique, mais les modèles d'apprentissage (IsolationForest, LOF) jugent ce mouvement plus inhabituel que 98 % de l'historique.",
  },
};

export const KIND_OPTIONS = (Object.keys(ANOMALY_KINDS) as AnomalyKind[]).map((value) => ({
  value,
  label: ANOMALY_KINDS[value].label,
}));

type StatusTab = { value: AnomalyStatus; slug: string; label: string };

/** The tab of the anomalies still to review (the default of /anomalies). */
export const NEW_TAB: StatusTab = { value: "NEW", slug: "nouvelles", label: "Nouvelles" };

/** The tabs of /anomalies, in the order of the review. */
export const STATUS_TABS: StatusTab[] = [
  NEW_TAB,
  { value: "CONFIRMED", slug: "confirmees", label: "Confirmées" },
  { value: "JUSTIFIED", slug: "justifiees", label: "Justifiées" },
  { value: "FALSE_POSITIVE", slug: "fausses-alertes", label: "Fausses alertes" },
];

export const STATUS_TONE: Record<AnomalyStatus, BadgeTone> = {
  NEW: "info",
  CONFIRMED: "danger",
  JUSTIFIED: "success",
  FALSE_POSITIVE: "neutral",
};

export const SCORE_EXPLANATION =
  "Score d'ensemble entre 0 et 1 : la force des règles déclenchées combinée aux scores des modèles IsolationForest et LOF (poids dans les paramètres). Risque moyen dès 0,40, élevé dès 0,70 par défaut.";

const SCORE_TONE = {
  HIGH: "bg-system-red",
  MEDIUM: "bg-system-orange",
  LOW: "bg-system-gray",
} as const;

/** The ensemble score as a short bar colored by risk (coral / amber / gray) and its value. */
export function ScoreBar({
  score,
  level,
  className,
}: {
  score: string;
  level: keyof typeof SCORE_TONE;
  className?: string;
}) {
  const value = Math.min(Math.max(Number(score), 0), 1);
  return (
    <div className={cn("flex items-center gap-2", className)}>
      <div
        role="img"
        aria-label={`Score ${formatScore(score)} sur 1`}
        className="h-1.5 w-16 overflow-hidden rounded-full bg-muted"
      >
        <div
          className={cn("h-full rounded-full", SCORE_TONE[level])}
          style={{ width: `${Math.max(value * 100, 4)}%` }}
        />
      </div>
      <span aria-hidden className="text-xs text-muted-foreground tabular-nums">
        {formatScore(score)}
      </span>
    </div>
  );
}

/** « 0,82 ». */
export function formatScore(score: string | number): string {
  return Number(score).toLocaleString("fr-FR", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

export const FACTOR_SOURCES: Record<ContributingFactor["source"], string> = {
  rule: "Règle",
  isolation_forest: "IsolationForest",
  local_outlier_factor: "LOF",
};

/** A factor's value as text: numbers in fr-FR (one decimal at most), text as is. */
export function factorValue(value: unknown): string {
  if (typeof value === "number") {
    return Number.isInteger(value) ? formatNumber(value) : formatOneDecimal(value);
  }
  if (typeof value === "string") return value;
  return "—";
}
