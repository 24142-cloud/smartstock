"use client";

import Link from "next/link";

import { SimulationChart } from "@/components/charts/simulation-chart";
import { GroupedList, GroupedListItem } from "@/components/grouped-list";
import { PriorityBadge, StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import {
  formatCurrency,
  formatDate,
  formatDateTime,
  formatOneDecimal,
  formatPercent,
  formatQuantity,
  formatRatio,
  formatWholeCurrency,
} from "@/lib/format";

import type { Recommendation, Simulation } from "./api";
import { daysLabel, dueLabel, ReplenishmentTerm, type TermKey } from "./labels";

function units(value: number): string {
  return formatQuantity(value, value === 1 ? "unité" : "unités");
}

function Fact({
  term,
  label,
  detail,
  children,
}: {
  term: TermKey;
  label: string;
  detail?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <GroupedListItem
      label={
        <ReplenishmentTerm term={term} className="text-left">
          {label}
        </ReplenishmentTerm>
      }
      description={detail}
    >
      <span data-numeric className="text-sm text-foreground tabular-nums">
        {children}
      </span>
    </GroupedListItem>
  );
}

/** The values the recommendation was computed from, each with its explanation. */
export function RecommendationFacts({ rec }: { rec: Recommendation }) {
  const source =
    rec.simulation.lead_time_source === "HISTORY"
      ? "Mesuré sur les commandes reçues"
      : "Délai déclaré du produit";
  return (
    <GroupedList tone="muted" title="Valeurs utilisées">
      <Fact
        term="demand"
        label="Demande moyenne"
        detail={`Écart-type ${formatOneDecimal(rec.demand_std_daily)} par jour`}
      >
        {formatOneDecimal(rec.avg_daily_demand)} / jour
      </Fact>
      <Fact term="leadTime" label="Délai de livraison" detail={source}>
        {daysLabel(rec.lead_time_mean_days)} ± {daysLabel(rec.lead_time_std_days)}
      </Fact>
      <Fact
        term="serviceLevel"
        label="Taux de service visé"
        detail={`Classe ${rec.product.abc_class ?? "C"}, z = ${formatRatio(rec.simulation.z)}`}
      >
        {formatPercent(rec.service_level)}
      </Fact>
      <Fact term="safetyStock" label="Stock de sécurité">
        {units(rec.safety_stock)}
      </Fact>
      <Fact term="reorderPoint" label="Point de commande">
        {units(rec.reorder_point)}
      </Fact>
      <Fact term="eoq" label="Quantité économique (EOQ)">
        {units(rec.eoq)}
      </Fact>
      <Fact
        term="position"
        label="Position de stock"
        detail={`${formatQuantity(rec.on_hand)} en stock + ${formatQuantity(rec.pending_qty)} à recevoir`}
      >
        {units(rec.inventory_position)}
      </Fact>
      <Fact term="cover" label="Couverture">
        {daysLabel(rec.days_of_cover)}
      </Fact>
    </GroupedList>
  );
}

function Comparison({ simulation }: { simulation: Simulation }) {
  const { recommended, current } = simulation;
  const rows: { term: TermKey; label: string; rec: string; cur: string }[] = [
    {
      term: "stockoutDays",
      label: "Jours de rupture",
      rec: formatQuantity(recommended.stockout_days),
      cur: formatQuantity(current.stockout_days),
    },
    {
      term: "fillRate",
      label: "Taux de service",
      rec: formatPercent(recommended.fill_rate),
      cur: formatPercent(current.fill_rate),
    },
    {
      term: "cost",
      label: "Coût total",
      rec: formatWholeCurrency(recommended.total_cost),
      cur: formatWholeCurrency(current.total_cost),
    },
  ];
  return (
    <table className="w-full text-sm">
      <caption className="sr-only">Politique recommandée et seuil actuel</caption>
      <thead>
        <tr className="text-xs text-muted-foreground">
          <th scope="col" className="py-2 text-left font-medium">
            Sur la période
          </th>
          <th scope="col" className="py-2 pl-4 text-right font-medium">
            Recommandée
          </th>
          <th scope="col" className="py-2 pl-4 text-right font-medium">
            <ReplenishmentTerm term="current">Seuil actuel</ReplenishmentTerm>
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.label} className="border-t border-border">
            <th scope="row" className="py-2 text-left font-normal">
              <ReplenishmentTerm term={row.term}>{row.label}</ReplenishmentTerm>
            </th>
            <td
              data-numeric
              className="py-2 pl-4 text-right font-semibold whitespace-nowrap tabular-nums"
            >
              {row.rec}
            </td>
            <td data-numeric className="py-2 pl-4 text-right whitespace-nowrap tabular-nums">
              {row.cur}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** The replayed months: the stock of both policies and their numbers. */
export function SimulationBlock({ rec }: { rec: Recommendation }) {
  const simulation = rec.simulation;
  const { recommended, current } = simulation;
  const period =
    simulation.start && simulation.end
      ? `du ${formatDate(`${simulation.start}T12:00:00Z`)} au ${formatDate(`${simulation.end}T12:00:00Z`)}`
      : "";
  return (
    <section className="flex flex-col gap-3" aria-label="Simulation de la politique">
      <div>
        <h3 className="text-sm font-bold">Simulation sur {simulation.months} mois</h3>
        <p className="text-xs text-muted-foreground">
          La demande réelle {period} rejouée jour par jour : commander au point de commande
          (recalculé chaque lundi), ou au seuil minimal de {formatQuantity(current.trigger)} comme
          aujourd&apos;hui.
        </p>
      </div>
      <SimulationChart
        points={simulation.daily}
        height={220}
        summary={`Stock simulé de ${rec.product.name} : ${formatQuantity(recommended.stockout_days)} jours de rupture avec la politique recommandée, ${formatQuantity(current.stockout_days)} avec le seuil actuel.`}
      />
      <Comparison simulation={simulation} />
      <p className="text-xs text-pretty text-muted-foreground">{simulation.sentence}</p>
    </section>
  );
}

function Decision({ rec }: { rec: Recommendation }) {
  if (rec.status === "OPEN") return null;
  const who = rec.decided_by?.full_name ?? "";
  const when = rec.decided_at ? formatDateTime(rec.decided_at) : "";
  if (rec.status === "ORDERED") {
    const line = rec.purchase_order_line;
    return (
      <p className="rounded-lg bg-system-green/12 px-4 py-3 text-sm">
        Commandée{who ? ` par ${who}` : ""} le {when}
        {line ? (
          <>
            {" "}
            :{" "}
            <Link
              href={`/commandes/${line.order_id}`}
              className="font-mono font-semibold text-link underline underline-offset-2"
            >
              {line.order_number}
            </Link>
          </>
        ) : null}
        .
      </p>
    );
  }
  return (
    <p className="rounded-lg bg-muted px-4 py-3 text-sm">
      Ignorée{who ? ` par ${who}` : ""} le {when} : {rec.dismiss_reason}
    </p>
  );
}

/**
 * Everything about one recommendation: decision, rationale, actions, values, simulation.
 * `split` puts the simulation in a second column (product page); `stacked` is the sheet.
 */
export function RecommendationDetails({
  rec,
  today,
  onOrder,
  onDismiss,
  layout = "stacked",
}: {
  rec: Recommendation;
  today: string;
  onOrder?: () => void;
  onDismiss?: () => void;
  layout?: "stacked" | "split";
}) {
  const open = rec.status === "OPEN";
  const summary = (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center gap-2">
        <PriorityBadge priority={rec.priority} />
        <StatusBadge tone="neutral">
          {formatQuantity(rec.suggested_qty)} à commander · {dueLabel(rec.suggested_date, today)}
        </StatusBadge>
        <span data-numeric className="text-sm font-semibold tabular-nums">
          {formatCurrency(rec.estimated_cost)}
        </span>
      </div>
      <Decision rec={rec} />
      <p className="text-sm leading-relaxed text-pretty">{rec.rationale}</p>
      {rec.within_budget === false ? (
        <p className="rounded-lg bg-system-orange/14 px-4 py-3 text-sm text-warning">
          {rec.budget_note}
        </p>
      ) : null}
      {open && (onOrder || onDismiss) ? (
        <div className="flex flex-wrap gap-2">
          {onOrder ? (
            // On the product page the primary action stays « Enregistrer une sortie ».
            <Button variant={layout === "split" ? "outline" : "default"} onClick={onOrder}>
              Créer la commande
            </Button>
          ) : null}
          {onDismiss ? (
            <Button variant="outline" onClick={onDismiss}>
              Ignorer
            </Button>
          ) : null}
        </div>
      ) : null}
      <RecommendationFacts rec={rec} />
    </div>
  );
  if (layout === "split") {
    return (
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-xl bg-card p-6 shadow-card">{summary}</div>
        <div className="rounded-xl bg-card p-6 shadow-card">
          <SimulationBlock rec={rec} />
        </div>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-6">
      {summary}
      <SimulationBlock rec={rec} />
    </div>
  );
}
