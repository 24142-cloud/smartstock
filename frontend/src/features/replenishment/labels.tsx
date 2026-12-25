import { Term } from "@/components/term";
import { formatDate, formatOneDecimal } from "@/lib/format";
import { cn } from "@/lib/utils";

import type { Priority } from "./api";

/** Plain-French explanations of the replenishment terms (tooltips). */
export const EXPLAIN = {
  demand:
    "Demande moyenne par jour attendue par les prévisions des prochaines semaines (ventes et usage interne).",
  spread:
    "Écart-type de la demande journalière : plus il est grand, plus la demande varie d'un jour à l'autre.",
  leadTime:
    "Délai moyen entre la commande et la réception complète, mesuré sur les commandes reçues du fournisseur (sinon le délai déclaré), avec son écart-type.",
  serviceLevel:
    "Probabilité visée de ne pas manquer de stock pendant un délai de livraison, fixée selon la classe ABC (A 98 %, B 95 %, C 90 % par défaut).",
  safetyStock:
    "Stock gardé en plus pour absorber les variations de la demande et du délai : z × √(délai × écart-type² + demande² × écart-type du délai²).",
  reorderPoint:
    "Quand la position de stock descend à ce niveau, il faut commander : demande pendant le délai de livraison + stock de sécurité.",
  eoq: "Quantité économique de commande (EOQ) : celle qui équilibre le coût de passation des commandes et le coût de stockage sur l'année.",
  position:
    "Stock en rayon plus ce qui reste à recevoir sur les commandes en cours : ce qui couvrira la demande à venir.",
  cover: "Nombre de jours que la position de stock couvre au rythme de la demande prévue.",
  fillRate: "Part de la demande servie depuis le stock (taux de service).",
  stockoutDays: "Jours terminés avec un stock nul, ou avec une demande qui n'a pas pu être servie.",
  cost: "Coût de stockage (valeur du stock × taux de possession) plus coût de passation des commandes.",
  current:
    "La règle actuelle : commander quand le stock descend au seuil minimal du produit, la quantité habituellement commandée.",
} as const;

export type TermKey = keyof typeof EXPLAIN;

export function ReplenishmentTerm({
  term,
  children,
  className,
}: {
  term: TermKey;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <Term explanation={EXPLAIN[term]} className={className}>
      {children}
    </Term>
  );
}

export const PRIORITY_OPTIONS: { value: Priority; label: string }[] = [
  { value: "HIGH", label: "Haute" },
  { value: "MEDIUM", label: "Moyenne" },
  { value: "LOW", label: "Basse" },
];

export const DUE_OPTIONS = [
  { value: "maintenant", label: "À commander maintenant" },
  { value: "plus-tard", label: "Plus tard" },
];

const COVER_TONE: Record<Priority, string> = {
  HIGH: "bg-system-red",
  MEDIUM: "bg-system-orange",
  LOW: "bg-system-gray",
};

/** « 12,3 j » (« — » without demand). */
export function daysLabel(value: string | number | null): string {
  if (value === null) return "—";
  return `${formatOneDecimal(value)}\u00a0j`;
}

/**
 * Days of cover against the lead time: the bar is the cover, the tick the lead time, on a
 * scale of twice the lead time plus a week (so MEDIUM sits past the tick, LOW near the
 * end). Colored by priority (coral / amber / gray), never by itself a status.
 */
export function CoverBar({
  cover,
  leadTime,
  priority,
  className,
}: {
  cover: string | null;
  leadTime: string;
  priority: Priority;
  className?: string;
}) {
  const lead = Number(leadTime);
  const days = cover === null ? null : Number(cover);
  const scale = Math.max(lead * 2 + 7, 1);
  const width = days === null ? 100 : Math.min(days / scale, 1) * 100;
  const tick = Math.min(lead / scale, 1) * 100;
  const label =
    days === null
      ? `Couverture non calculée, délai ${daysLabel(leadTime)}`
      : `Couverture ${daysLabel(days)} pour un délai de ${daysLabel(leadTime)}`;
  return (
    <div className={cn("flex min-w-0 flex-col gap-1", className)}>
      <div
        role="img"
        aria-label={label}
        className="relative h-1.5 w-full overflow-hidden rounded-full bg-muted"
      >
        <div
          className={cn("h-full rounded-full", COVER_TONE[priority])}
          style={{ width: `${Math.max(width, days === 0 ? 0 : 3)}%` }}
        />
        <div
          aria-hidden
          className="absolute inset-y-0 w-0.5 bg-foreground/70"
          style={{ left: `calc(${tick}% - 1px)` }}
        />
      </div>
      <span aria-hidden className="text-xs text-muted-foreground tabular-nums">
        {daysLabel(days)} <span className="text-foreground/70">/ délai {daysLabel(leadTime)}</span>
      </span>
    </div>
  );
}

/** « Aujourd'hui » for an order to place now, else the date. */
export function dueLabel(suggestedDate: string, today: string): string {
  return suggestedDate <= today ? "Aujourd'hui" : formatDate(`${suggestedDate}T12:00:00Z`);
}
