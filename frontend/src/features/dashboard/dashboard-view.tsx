"use client";

import { ArrowUpFromLine, ClipboardList, FileDown, Loader2, PackageSearch } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { MovementsChart } from "@/components/charts/movements-chart";
import { Sparkline } from "@/components/charts/sparkline";
import { KpiTile } from "@/components/kpi-tile";
import { SegmentedControl } from "@/components/segmented-control";
import { EmptyState } from "@/components/states/empty-state";
import { ErrorState } from "@/components/states/error-state";
import { PriorityBadge, RiskBadge, StatusBadge, StockStatusBadge } from "@/components/status-badge";
import { ANOMALY_KINDS } from "@/features/anomalies/labels";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ClassCell } from "@/features/analytics/classes";
import { DashboardForecastCard } from "@/features/forecasts/dashboard-forecast";
import { Skeleton } from "@/components/ui/skeleton";
import { useMovementSheet } from "@/features/movements/movement-sheet";
import { MovementTypeLabel, signedQuantity } from "@/features/movements/movement-columns";
import { downloadReport, problemOf } from "@/features/reports/api";
import { useSession } from "@/lib/auth/session";
import {
  countLabel,
  formatCompactCurrency,
  formatDate,
  formatNumber,
  formatQuantity,
  formatRelative,
  formatTime,
  formatWholeCurrency,
} from "@/lib/format";

import {
  useDashboardSummary,
  useMovementsChart,
  useTopProducts,
  type ChartPeriod,
  type DashboardSummary,
  type MovementsChartData,
  type TopProduct,
} from "./api";

type PeriodInfo = {
  /** In the URL (`?periode=7j`). */
  param: string;
  label: string;
  /** « Sorties sur les 30 derniers jours ». */
  span: string;
  /** Days of the most / least requested products. */
  days: number;
  granularity: string;
  xTitle: string;
};

const PERIODS: Record<ChartPeriod, PeriodInfo> = {
  "7d": {
    param: "7j",
    label: "7 j",
    span: "7 derniers jours",
    days: 7,
    granularity: "par jour",
    xTitle: "Jour",
  },
  "30d": {
    param: "30j",
    label: "30 j",
    span: "30 derniers jours",
    days: 30,
    granularity: "par jour",
    xTitle: "Jour",
  },
  "90d": {
    param: "90j",
    label: "90 j",
    span: "13 dernières semaines",
    days: 90,
    granularity: "par semaine",
    xTitle: "Semaine (lundi)",
  },
  "12m": {
    param: "12m",
    label: "12 mois",
    span: "12 derniers mois",
    days: 365,
    granularity: "par mois",
    xTitle: "Mois",
  },
};
const DEFAULT_PERIOD: ChartPeriod = "30d";
const PERIOD_OPTIONS = (Object.keys(PERIODS) as ChartPeriod[]).map((value) => ({
  value,
  label: PERIODS[value].label,
}));
const MONTHS = [
  "janv.",
  "févr.",
  "mars",
  "avr.",
  "mai",
  "juin",
  "juil.",
  "août",
  "sept.",
  "oct.",
  "nov.",
  "déc.",
];

/** The period of the URL (`?periode=90j`), 30 days by default. */
function usePeriod(): [ChartPeriod, (period: ChartPeriod) => void] {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const fromUrl = (Object.keys(PERIODS) as ChartPeriod[]).find(
    (key) => PERIODS[key].param === params.get("periode"),
  );
  const setPeriod = (period: ChartPeriod) => {
    const next = new URLSearchParams(params.toString());
    if (period === DEFAULT_PERIOD) next.delete("periode");
    else next.set("periode", PERIODS[period].param);
    const query = next.toString();
    router.replace(query ? `${pathname}?${query}` : pathname, { scroll: false });
  };
  return [fromUrl ?? DEFAULT_PERIOD, setPeriod];
}

/** « 2026-12-14 » → « 14/12 », or « déc. 26 » for a month (no time-zone shift). */
function bucketLabel(day: string, granularity: MovementsChartData["granularity"]): string {
  const [year, month, date] = day.split("-");
  if (granularity === "month") return `${MONTHS[Number(month) - 1]} ${year?.slice(2)}`;
  return `${date}/${month}`;
}

/** « +4 % », « −12 % », or nothing without a base to compare with. */
function change(current: number, previous: number): string | null {
  if (previous <= 0) return null;
  const ratio = Math.round(((current - previous) / previous) * 100);
  if (ratio === 0) return "stable";
  return `${ratio > 0 ? "+" : "−"}${formatNumber(Math.abs(ratio))}\u00a0%`;
}

/** « 30 derniers jours », « 12 derniers mois ». */
function daysLabel(days: number): string {
  return days === 365 ? "12 derniers mois" : `${days} derniers jours`;
}

function units(count: number): string {
  return formatQuantity(count, Math.abs(count) > 1 ? "unités" : "unité");
}

// ─── Header ───────────────────────────────────────────────────────────

function HeadlineFigure({
  label,
  value,
  unit,
  loading,
}: {
  label: string;
  value: string;
  unit?: string;
  loading: boolean;
}) {
  return (
    <div className="min-w-0">
      <p className="text-sm text-muted-foreground">{label}</p>
      {loading ? (
        <Skeleton className="mt-1 h-9 w-28" />
      ) : (
        <p data-numeric className="mt-1 h-9 text-[1.75rem] leading-9 font-bold whitespace-nowrap">
          {value}
          {unit ? (
            <span className="ml-1.5 text-sm font-semibold text-muted-foreground">{unit}</span>
          ) : null}
        </p>
      )}
    </div>
  );
}

function DashboardHeader({
  summary,
  chart,
  period,
  onPeriodChange,
}: {
  summary: DashboardSummary | undefined;
  chart: MovementsChartData | undefined;
  period: ChartPeriod;
  onPeriodChange: (period: ChartPeriod) => void;
}) {
  const user = useSession();
  const openMovement = useMovementSheet();
  const kpis = summary?.kpis;
  const [exporting, setExporting] = useState(false);
  const exportStockState = async () => {
    setExporting(true);
    try {
      const filename = await downloadReport("stock-state", {}, "pdf");
      toast.success("PDF téléchargé", { description: filename });
    } catch (error) {
      toast.error("Téléchargement impossible", { description: problemOf(error) });
    } finally {
      setExporting(false);
    }
  };
  return (
    <header className="flex flex-col gap-6 xl:flex-row xl:items-end xl:justify-between">
      <div className="min-w-0 space-y-4">
        <div className="space-y-1">
          <h1 className="text-title font-bold">Bonjour {user.first_name}</h1>
          {summary ? (
            <p className="text-[0.9375rem] text-muted-foreground">
              Situation au {formatDate(summary.generated_at)} à {formatTime(summary.generated_at)}
            </p>
          ) : (
            <Skeleton className="h-5 w-56" />
          )}
        </div>
        <SegmentedControl
          label="Période du graphique et des classements"
          options={PERIOD_OPTIONS}
          value={period}
          onValueChange={onPeriodChange}
        />
      </div>
      <div className="flex flex-wrap items-end gap-x-8 gap-y-4">
        <HeadlineFigure
          label={`Sorties sur les ${PERIODS[period].span}`}
          value={chart ? formatQuantity(chart.totals.out_qty) : ""}
          unit="unités"
          loading={!chart}
        />
        <div className="hidden h-12 w-px bg-border sm:block" aria-hidden />
        <HeadlineFigure
          label="Commandes en cours"
          value={kpis ? formatNumber(kpis.open_orders) : ""}
          unit={kpis && kpis.late_orders > 0 ? `dont ${kpis.late_orders} en retard` : undefined}
          loading={!kpis}
        />
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            disabled={exporting}
            aria-label="Exporter l'état du stock en PDF"
            onClick={() => void exportStockState()}
          >
            {exporting ? (
              <Loader2 className="animate-spin" aria-hidden />
            ) : (
              <FileDown strokeWidth={1.5} aria-hidden />
            )}
            Exporter
          </Button>
          <Button onClick={() => openMovement({ type: "OUT" })}>
            <ArrowUpFromLine strokeWidth={1.75} aria-hidden />
            Enregistrer une sortie
          </Button>
        </div>
      </div>
    </header>
  );
}

// ─── KPI tiles ────────────────────────────────────────────────────────

function KpiTiles({ summary }: { summary: DashboardSummary | undefined }) {
  const kpis = summary?.kpis;
  const loading = !kpis;
  const value = (number: number | undefined) => (number === undefined ? "" : formatNumber(number));

  let stockHint = "";
  if (kpis) {
    const variation = change(Number(kpis.stock_value), Number(kpis.stock_value_30_days_ago));
    stockHint = `${formatWholeCurrency(kpis.stock_value)}${
      variation ? `, ${variation === "stable" ? "stable" : variation} sur 30 jours` : ""
    }`;
  }
  const onOrder = (count: number, total: number) =>
    count === 0 ? "aucun déjà en commande" : `${count === total ? "tous" : count} déjà en commande`;

  return (
    <section aria-label="Indicateurs" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <KpiTile
        label="Produits actifs"
        value={value(kpis?.active_products)}
        hint={
          kpis
            ? kpis.products_added_this_month > 0
              ? `+${kpis.products_added_this_month} ce mois`
              : "Aucun ajout ce mois"
            : undefined
        }
        href="/produits"
        loading={loading}
      />
      <KpiTile
        label="Catégories"
        value={value(kpis?.categories)}
        hint={
          kpis
            ? kpis.categories_with_open_alerts > 0
              ? `${kpis.categories_with_open_alerts} avec une alerte ouverte`
              : "Aucune alerte ouverte"
            : undefined
        }
        href="/categories"
        loading={loading}
      />
      <KpiTile
        label="Fournisseurs"
        value={value(kpis?.suppliers)}
        hint={
          kpis
            ? `${kpis.open_orders === 0 ? "Aucune commande" : countLabel(kpis.open_orders, "commande", "", true)} en cours${
                kpis.late_orders > 0 ? `, dont ${kpis.late_orders} en retard` : ""
              }`
            : undefined
        }
        href="/fournisseurs"
        loading={loading}
      />
      <KpiTile
        label="Valeur du stock"
        value={kpis ? formatCompactCurrency(kpis.stock_value) : ""}
        hint={stockHint}
        href="/produits?tri=-stock_value"
        loading={loading}
      />
      <KpiTile
        label="En rupture"
        value={value(kpis?.out_of_stock)}
        tone={kpis && kpis.out_of_stock > 0 ? "danger" : "default"}
        hint={
          kpis
            ? `sur ${countLabel(kpis.active_products, "produit")}${
                kpis.out_of_stock > 0
                  ? `, ${onOrder(kpis.out_of_stock_on_order, kpis.out_of_stock)}`
                  : ""
              }`
            : undefined
        }
        href="/produits?etat=out"
        loading={loading}
      />
      <KpiTile
        label="Stock faible"
        value={value(kpis?.low_stock)}
        tone={kpis && kpis.low_stock > 0 ? "warning" : "default"}
        hint={
          kpis
            ? kpis.low_stock > 0
              ? `Sous le seuil minimal, ${onOrder(kpis.low_stock_on_order, kpis.low_stock)}`
              : "Aucun produit sous son seuil minimal"
            : undefined
        }
        href="/produits?etat=low"
        loading={loading}
      />
    </section>
  );
}

// ─── Movements chart ──────────────────────────────────────────────────

const CHART_HEIGHT = 360;

function MovementsCard({
  period,
  query,
}: {
  period: ChartPeriod;
  query: ReturnType<typeof useMovementsChart>;
}) {
  const info = PERIODS[period];
  const chart = query.data;
  let description = `Unités entrées et sorties ${info.granularity}, ${info.span}.`;
  if (chart) {
    const variation = chart.previous_totals
      ? change(chart.totals.out_qty, chart.previous_totals.out_qty)
      : null;
    if (variation === "stable")
      description += " Sorties stables par rapport à la période précédente.";
    else if (variation) description += ` Sorties ${variation} par rapport à la période précédente.`;
  }
  return (
    <Card variant="featured" className="lg:col-span-2">
      <CardHeader>
        <CardTitle>
          <h2>Mouvements de stock</h2>
        </CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent>
        {query.isError && !chart ? (
          <ErrorState
            className="py-24"
            title="Impossible de charger le graphique"
            onRetry={() => void query.refetch()}
          />
        ) : chart ? (
          <MovementsChart
            surface="featured"
            height={CHART_HEIGHT}
            labels={chart.points.map((point) => bucketLabel(point.date, chart.granularity))}
            entries={chart.points.map((point) => point.in_qty)}
            exits={chart.points.map((point) => point.out_qty)}
            titles={{ x: info.xTitle, y: "Unités" }}
            summary={`Entrées et sorties ${info.granularity} sur les ${info.span} : ${units(
              chart.totals.in_qty,
            )} entrées, ${units(chart.totals.out_qty)} sorties.`}
          />
        ) : (
          <Skeleton className="w-full rounded-lg bg-white/10" style={{ height: CHART_HEIGHT }} />
        )}
      </CardContent>
    </Card>
  );
}

// ─── À traiter ────────────────────────────────────────────────────────

function GroupHeader({ title, count, href }: { title: string; count?: number; href?: string }) {
  return (
    <div className="flex items-center justify-between gap-2 pb-1">
      <h3 className="flex items-center gap-2 text-sm font-semibold">
        {title}
        {count !== undefined ? (
          <span
            data-numeric
            className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-muted px-1.5 text-xs font-semibold tabular-nums"
          >
            {formatNumber(count)}
          </span>
        ) : null}
      </h3>
      {href ? (
        <Link
          href={href}
          className="rounded-full text-xs font-semibold text-link underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
        >
          Voir tout<span className="sr-only"> : {title.toLowerCase()}</span>
        </Link>
      ) : null}
    </div>
  );
}

const ROW = "flex h-12 items-center gap-3 border-t border-border first:border-t-0";

function RowsSkeleton() {
  return (
    <ul aria-hidden>
      {Array.from({ length: 5 }, (_, index) => (
        <li key={index} className={ROW}>
          <Skeleton className="h-8 flex-1" />
          <Skeleton className="h-5 w-20" />
        </li>
      ))}
    </ul>
  );
}

function daysLate(expected: string, today: string): number {
  return Math.round((Date.parse(today) - Date.parse(expected)) / 86_400_000);
}

function ToProcessCard({ query }: { query: ReturnType<typeof useDashboardSummary> }) {
  const data = query.data?.to_process;
  const today = query.data ? query.data.generated_at.slice(0, 10) : "";
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2>À traiter</h2>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-5">
        {query.isError && !data ? (
          <ErrorState className="py-16" onRetry={() => void query.refetch()} />
        ) : (
          <>
            <section aria-label="Commandes à passer">
              <GroupHeader
                title="Commandes à passer"
                count={data?.recommendations.count}
                href="/reapprovisionnement?echeance=maintenant"
              />
              {!data ? (
                <RowsSkeleton />
              ) : data.recommendations.run_id === null ? (
                <p className="flex min-h-12 items-center text-sm text-muted-foreground">
                  Le réapprovisionnement n&apos;a pas encore été calculé.
                </p>
              ) : data.recommendations.items.length === 0 ? (
                <p className="flex min-h-12 items-center text-sm text-muted-foreground">
                  Aucune commande à passer aujourd&apos;hui : chaque produit est au-dessus de son
                  point de commande.
                </p>
              ) : (
                <ul>
                  {data.recommendations.items.map((rec) => (
                    <li key={rec.id} className={ROW} title={rec.rationale}>
                      <div className="min-w-0 flex-1 leading-tight">
                        <Link
                          href={`/reapprovisionnement?recommandation=${rec.id}`}
                          className="block truncate text-sm font-medium outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
                        >
                          {rec.product.name}
                        </Link>
                        <span data-numeric className="text-xs text-muted-foreground tabular-nums">
                          {units(rec.suggested_qty)} · {formatWholeCurrency(rec.estimated_cost)}
                          {rec.suggested_date < today
                            ? ` · à passer depuis le ${formatDate(`${rec.suggested_date}T12:00:00Z`)}`
                            : ""}
                        </span>
                      </div>
                      <PriorityBadge priority={rec.priority} />
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section aria-label="Alertes ouvertes">
              <GroupHeader
                title="Alertes ouvertes"
                count={data?.open_alerts.count}
                href="/alertes"
              />
              {!data ? (
                <RowsSkeleton />
              ) : data.open_alerts.items.length === 0 ? (
                <p className="flex h-12 items-center text-sm text-muted-foreground">
                  Aucune alerte ouverte : chaque produit est au-dessus de son seuil.
                </p>
              ) : (
                <ul>
                  {data.open_alerts.items.map((alert) => (
                    <li key={alert.id} className={ROW}>
                      <div className="min-w-0 flex-1 leading-tight">
                        <Link
                          href={`/produits/${alert.product.id}`}
                          className="block truncate text-sm font-medium outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
                          title={alert.product.name}
                        >
                          {alert.product.name}
                        </Link>
                        <span data-numeric className="text-xs text-muted-foreground tabular-nums">
                          {units(alert.product.quantity)}, seuil{" "}
                          {formatQuantity(alert.product.min_threshold)}
                        </span>
                      </div>
                      <StockStatusBadge status={alert.product.stock_status} />
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section aria-label="Anomalies à risque élevé">
              <GroupHeader
                title="Anomalies à risque élevé"
                count={data?.high_risk_anomalies.count}
                href="/anomalies?risque=HIGH"
              />
              {!data ? (
                <RowsSkeleton />
              ) : data.high_risk_anomalies.run_id === null ? (
                <p className="flex min-h-12 items-center text-sm text-muted-foreground">
                  La détection d&apos;anomalies n&apos;a pas encore été lancée.
                </p>
              ) : data.high_risk_anomalies.items.length === 0 ? (
                <p className="flex min-h-12 items-center text-sm text-muted-foreground">
                  Aucune anomalie à risque élevé à vérifier.
                </p>
              ) : (
                <ul>
                  {data.high_risk_anomalies.items.map((anomaly) => (
                    <li key={anomaly.id} className={ROW} title={anomaly.explanation}>
                      <div className="min-w-0 flex-1 leading-tight">
                        <Link
                          href={`/anomalies/${anomaly.id}`}
                          className="block truncate text-sm font-medium outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
                        >
                          {anomaly.product.name}
                        </Link>
                        <span data-numeric className="text-xs text-muted-foreground tabular-nums">
                          {ANOMALY_KINDS[anomaly.kind].label} · {formatDate(anomaly.occurred_at)}
                        </span>
                      </div>
                      <RiskBadge level={anomaly.risk_level} />
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section aria-label="Risque de rupture avant livraison">
              <GroupHeader title="Risque de rupture" count={data?.stockout_risks.count} />
              {!data ? (
                <RowsSkeleton />
              ) : data.stockout_risks.run_id === null ? (
                <p className="flex min-h-12 items-center text-sm text-muted-foreground">
                  Les prévisions n&apos;ont pas encore été calculées.
                </p>
              ) : data.stockout_risks.items.length === 0 ? (
                <p className="flex min-h-12 items-center text-sm text-muted-foreground">
                  D&apos;après les prévisions, aucun produit ne manquera avant sa prochaine
                  livraison.
                </p>
              ) : (
                <ul>
                  {data.stockout_risks.items.map((risk) => (
                    <li key={risk.product.id} className={ROW} title={risk.explanation}>
                      <div className="min-w-0 flex-1 leading-tight">
                        <Link
                          href={`/previsions/${risk.product.id}`}
                          className="block truncate text-sm font-medium outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
                        >
                          {risk.product.name}
                        </Link>
                        <span data-numeric className="text-xs text-muted-foreground tabular-nums">
                          {risk.delivery_source === "ORDER"
                            ? `Livraison ${risk.order_number ?? ""} le ${formatDate(risk.next_delivery_date)}`
                            : `Sans commande : livraison au plus tôt le ${formatDate(risk.next_delivery_date)}`}
                        </span>
                      </div>
                      <StatusBadge tone="danger">
                        {risk.days_left <= 0
                          ? "Rupture cette semaine"
                          : `Rupture dans ${risk.days_left} j`}
                      </StatusBadge>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section aria-label="Commandes attendues">
              <GroupHeader
                title="Commandes attendues"
                count={data?.due_orders.count}
                href="/commandes?statut=PENDING&statut=PARTIALLY_RECEIVED&tri=expected_at"
              />
              {!data ? (
                <RowsSkeleton />
              ) : data.due_orders.items.length === 0 ? (
                <p className="flex h-12 items-center text-sm text-muted-foreground">
                  Aucune livraison attendue aujourd&apos;hui ni en retard.
                </p>
              ) : (
                <ul>
                  {data.due_orders.items.map((order) => {
                    const late = order.expected_at ? daysLate(order.expected_at, today) : 0;
                    return (
                      <li key={order.id} className={ROW}>
                        <div className="min-w-0 flex-1 leading-tight">
                          <Link
                            href={`/commandes/${order.id}`}
                            className="block font-mono text-[0.8125rem] font-medium outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
                          >
                            {order.number}
                          </Link>
                          <span
                            className="block truncate text-xs text-muted-foreground"
                            title={order.supplier.name}
                          >
                            {order.supplier.name}
                          </span>
                        </div>
                        {late > 0 ? (
                          <StatusBadge tone="danger">En retard de {late} j</StatusBadge>
                        ) : (
                          <StatusBadge tone="info">Aujourd&apos;hui</StatusBadge>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
            </section>
            <section aria-label="Produits à surveiller">
              <GroupHeader
                title="Produits à surveiller"
                count={data?.watch_products.count}
                href="/classification?surveiller=1"
              />
              {!data ? (
                <RowsSkeleton />
              ) : data.watch_products.run_id === null ? (
                <p className="flex min-h-12 items-center text-sm text-muted-foreground">
                  La classification ABC/XYZ n&apos;a pas encore été calculée.
                </p>
              ) : data.watch_products.items.length === 0 ? (
                <p className="flex min-h-12 items-center text-sm text-muted-foreground">
                  Aucun produit de forte valeur à la demande imprévisible, aucun changement de
                  classe.
                </p>
              ) : (
                <ul>
                  {data.watch_products.items.map((item) => (
                    <li key={item.id} className={ROW}>
                      <div className="min-w-0 flex-1 leading-tight">
                        <Link
                          href={`/produits/${item.product.id}`}
                          className="block truncate text-sm font-medium outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
                          title={item.product.name}
                        >
                          {item.product.name}
                        </Link>
                        <span className="text-xs text-muted-foreground">
                          {item.class_changed && item.previous_cell
                            ? `Passé de ${item.previous_cell} à ${item.cell}`
                            : XYZ_HINT[item.xyz_class]}
                        </span>
                      </div>
                      <ClassCell abc={item.abc_class} xyz={item.xyz_class} />
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </>
        )}
      </CardContent>
    </Card>
  );
}

/** Why an attention cell is watched, shown under the product name. */
const XYZ_HINT: Record<string, string> = {
  X: "Forte valeur",
  Y: "Forte valeur, demande variable",
  Z: "Demande très irrégulière",
};

// ─── Most / least requested products ──────────────────────────────────

function TopProductsCard({ order, period }: { order: "most" | "least"; period: ChartPeriod }) {
  const info = PERIODS[period];
  const query = useTopProducts(order, info.days);
  const title = order === "most" ? "Produits les plus demandés" : "Produits les moins demandés";
  const rows: TopProduct[] | undefined = query.data;
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2>{title}</h2>
        </CardTitle>
        <CardDescription>
          {order === "most"
            ? `Ventes et usage interne, ${daysLabel(info.days)}.`
            : `Le stock qui dort, ${daysLabel(info.days)}.`}
        </CardDescription>
      </CardHeader>
      <CardContent>
        {query.isError && !rows ? (
          <ErrorState className="py-10" onRetry={() => void query.refetch()} />
        ) : !rows ? (
          <ul aria-hidden>
            {Array.from({ length: 5 }, (_, index) => (
              <li
                key={index}
                className="flex h-14 items-center gap-3 border-t border-border first:border-t-0"
              >
                <Skeleton className="h-8 flex-1" />
                <Skeleton className="h-7 w-24" />
                <Skeleton className="h-8 w-20" />
              </li>
            ))}
          </ul>
        ) : rows.length === 0 ? (
          <EmptyState
            className="py-8"
            icon={PackageSearch}
            title="Aucune vente sur la période"
            description="Les produits vendus ou utilisés en interne apparaîtront ici."
          />
        ) : (
          <ul>
            {rows.map((row) => (
              <li
                key={row.product.id}
                className="flex h-14 items-center gap-3 border-t border-border first:border-t-0"
              >
                <div className="min-w-0 flex-1 leading-tight">
                  <Link
                    href={`/produits/${row.product.id}`}
                    className="block truncate text-sm font-medium outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
                    title={row.product.name}
                  >
                    {row.product.name}
                  </Link>
                  <span className="font-mono text-xs text-muted-foreground">
                    {row.product.reference}
                  </span>
                </div>
                <Sparkline values={row.trend} />
                <div className="w-24 shrink-0 text-right leading-tight">
                  <p data-numeric className="text-sm font-semibold tabular-nums">
                    {units(row.demand_qty)}
                  </p>
                  <p data-numeric className="text-xs text-muted-foreground tabular-nums">
                    {formatWholeCurrency(row.demand_value)}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

// ─── Latest operations ────────────────────────────────────────────────

function RecentMovementsCard({ query }: { query: ReturnType<typeof useDashboardSummary> }) {
  const movements = query.data?.recent_movements;
  const now = new Date();
  return (
    <Card>
      <CardHeader className="grid-cols-[1fr_auto] items-center">
        <CardTitle>
          <h2>Dernières opérations</h2>
        </CardTitle>
        <Link
          href="/mouvements"
          className="rounded-full text-xs font-semibold text-link underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
        >
          Voir tout<span className="sr-only"> : mouvements</span>
        </Link>
      </CardHeader>
      <CardContent className="px-0">
        {query.isError && !movements ? (
          <ErrorState className="py-10" onRetry={() => void query.refetch()} />
        ) : movements && movements.length === 0 ? (
          <EmptyState
            className="py-8"
            icon={ClipboardList}
            title="Aucun mouvement enregistré"
            description="Les entrées, sorties et ajustements apparaîtront ici dès le premier."
          />
        ) : (
          <table
            className="w-full table-fixed text-table"
            aria-label="Dernières opérations"
            aria-busy={!movements}
          >
            {/* The product takes what the fixed columns leave. */}
            <colgroup>
              <col className="w-44" />
              <col className="w-36" />
              <col />
              <col className="w-24" />
              <col className="w-48" />
            </colgroup>
            <thead>
              <tr className="text-left text-xs text-muted-foreground">
                <th scope="col" className="h-9 px-5 font-medium">
                  Quand
                </th>
                <th scope="col" className="h-9 px-3 font-medium">
                  Type
                </th>
                <th scope="col" className="h-9 px-3 font-medium">
                  Produit
                </th>
                <th scope="col" className="h-9 px-3 text-right font-medium">
                  Quantité
                </th>
                <th scope="col" className="h-9 px-5 font-medium">
                  Saisi par
                </th>
              </tr>
            </thead>
            <tbody>
              {movements
                ? movements.map((movement) => (
                    <tr key={movement.id} className="h-11 border-t border-border">
                      <td className="px-5 whitespace-nowrap">
                        <span className="block leading-tight">
                          {formatRelative(movement.occurred_at, now)}
                        </span>
                        <span className="text-xs text-muted-foreground tabular-nums">
                          {formatDate(movement.occurred_at)} {formatTime(movement.occurred_at)}
                        </span>
                      </td>
                      <td className="px-3">
                        <MovementTypeLabel movement={movement} />
                      </td>
                      <td className="px-3">
                        <Link
                          href={`/produits/${movement.product.id}`}
                          className="block truncate font-medium outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
                          title={movement.product.name}
                        >
                          {movement.product.name}
                        </Link>
                      </td>
                      <td
                        data-numeric
                        className="px-3 text-right font-semibold whitespace-nowrap tabular-nums"
                      >
                        {signedQuantity(movement)}
                      </td>
                      <td className="truncate px-5 text-muted-foreground">
                        {movement.created_by.full_name}
                      </td>
                    </tr>
                  ))
                : Array.from({ length: 10 }, (_, index) => (
                    <tr key={index} className="h-11 border-t border-border" aria-hidden>
                      <td className="px-5">
                        <Skeleton className="h-4 w-24" />
                      </td>
                      <td className="px-3">
                        <Skeleton className="h-4 w-20" />
                      </td>
                      <td className="px-3">
                        <Skeleton className="h-4 w-48" />
                      </td>
                      <td className="px-3">
                        <Skeleton className="ml-auto h-4 w-10" />
                      </td>
                      <td className="px-5">
                        <Skeleton className="h-4 w-28" />
                      </td>
                    </tr>
                  ))}
            </tbody>
          </table>
        )}
      </CardContent>
    </Card>
  );
}

// ─── Page ─────────────────────────────────────────────────────────────

/**
 * The manager's daily view (frontend/CLAUDE.md « Tableau de bord »): what is running out,
 * what arrives, what moved, what the forecasts expect and which products should run out
 * before their next delivery. Recommendations and anomalies join it in Phase 7.
 */
export function DashboardView() {
  const [period, setPeriod] = usePeriod();
  const summary = useDashboardSummary();
  const chart = useMovementsChart(period);
  return (
    <div className="flex flex-col gap-6">
      <DashboardHeader
        summary={summary.data}
        chart={chart.data}
        period={period}
        onPeriodChange={setPeriod}
      />
      {summary.isError && !summary.data ? (
        <Card>
          <ErrorState
            title="Impossible de charger le tableau de bord"
            onRetry={() => void summary.refetch()}
          />
        </Card>
      ) : (
        <KpiTiles summary={summary.data} />
      )}
      <div className="grid gap-4 lg:grid-cols-3">
        <MovementsCard period={period} query={chart} />
        <ToProcessCard query={summary} />
      </div>
      <DashboardForecastCard
        forecast={summary.data?.forecast_summary}
        loading={summary.isPending}
        isError={summary.isError}
        onRetry={() => void summary.refetch()}
      />
      <div className="grid gap-4 lg:grid-cols-2">
        <TopProductsCard order="most" period={period} />
        <TopProductsCard order="least" period={period} />
      </div>
      <RecentMovementsCard query={summary} />
    </div>
  );
}
