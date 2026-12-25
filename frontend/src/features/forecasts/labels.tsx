import { ArrowDownRight, ArrowRight, ArrowUpRight } from "lucide-react";

import { StatusBadge } from "@/components/status-badge";
import { Term } from "@/components/term";

import type { TrendDirection } from "./api";

/** Plain-French explanations of the forecasting terms (tooltips). */
export const EXPLAIN = {
  accuracy:
    "100 % moins le WAPE : la part de la demande réelle que la prévision a bien estimée, mesurée en testant le modèle sur les dernières semaines de l'historique.",
  realized:
    "Les prévisions des semaines déjà écoulées comparées à la demande réelle (12 dernières semaines au plus).",
  wape: "Erreur absolue pondérée : somme des écarts entre prévu et réel divisée par la demande réelle. 0 % = parfait ; elle reste calculable quand certaines semaines sont sans demande.",
  mae: "Écart moyen entre prévu et réel, en unités par semaine.",
  rmse: "Comme l'écart moyen, mais les grosses erreurs comptent davantage.",
  bias: "Écart moyen signé : positif, le modèle prévoit trop ; négatif, pas assez.",
  naive:
    "La prévision la plus simple : la demande de la dernière semaine reconduite. Un modèle n'est retenu que s'il fait mieux qu'elle.",
  interval:
    "La demande réelle devrait se situer dans cette fourchette 8 semaines sur 10, d'après les écarts observés en testant le modèle.",
  lowConfidence:
    "Moins de 8 semaines d'historique : la prévision vient du modèle global, appris sur tous les produits, et reste approximative.",
  expected: "Somme de la demande prévue sur l'horizon, avec sa fourchette à 80 %.",
} as const;

const TRENDS: Record<TrendDirection, { label: string; tone: "info" | "warning" | "neutral" }> = {
  UP: { label: "En hausse", tone: "info" },
  DOWN: { label: "En baisse", tone: "warning" },
  STABLE: { label: "Stable", tone: "neutral" },
};

const TREND_ICONS = { UP: ArrowUpRight, DOWN: ArrowDownRight, STABLE: ArrowRight } as const;

/** « En hausse » / « En baisse » / « Stable »: the last 12 weeks against the 12 before. */
export function TrendBadge({
  direction,
  label,
}: {
  direction: TrendDirection | null | undefined;
  label?: string;
}) {
  if (!direction) {
    return <span className="text-xs text-muted-foreground">Historique court</span>;
  }
  const trend = TRENDS[direction];
  const Icon = TREND_ICONS[direction];
  const badge = (
    <StatusBadge tone={trend.tone}>
      <Icon className="size-3.5" strokeWidth={1.75} aria-hidden />
      {trend.label}
    </StatusBadge>
  );
  return label ? (
    <span title={label} aria-label={`${trend.label} : ${label}`}>
      {badge}
    </span>
  ) : (
    badge
  );
}

/** « Confiance faible » (short history, global model) or « Normale ». */
export function ConfidenceBadge({ low }: { low: boolean }) {
  return low ? (
    <StatusBadge tone="warning">Confiance faible</StatusBadge>
  ) : (
    <span className="text-xs text-muted-foreground">Normale</span>
  );
}

/** A term with its tooltip, for column headers and metric labels. */
export function ForecastTerm({
  term,
  children,
}: {
  term: keyof typeof EXPLAIN;
  children: React.ReactNode;
}) {
  return <Term explanation={EXPLAIN[term]}>{children}</Term>;
}

export const PROFILE_OPTIONS = [
  { value: "SMOOTH", label: "Régulière" },
  { value: "ERRATIC", label: "Erratique" },
  { value: "INTERMITTENT", label: "Intermittente" },
  { value: "LUMPY", label: "Sporadique" },
  { value: "NO_DEMAND", label: "Aucune demande" },
];

export const CONFIDENCE_OPTIONS = [
  { value: "faible", label: "Confiance faible" },
  { value: "normale", label: "Confiance normale" },
];

export const TREND_OPTIONS = (Object.keys(TRENDS) as TrendDirection[]).map((value) => ({
  value,
  label: TRENDS[value].label,
}));
