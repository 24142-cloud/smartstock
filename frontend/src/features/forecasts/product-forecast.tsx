"use client";

import { TrendingUp } from "lucide-react";
import Link from "next/link";

import { ForecastChart, type ForecastPoint } from "@/components/charts/forecast-chart";
import { GroupedList, GroupedListItem } from "@/components/grouped-list";
import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/states/empty-state";
import { ErrorPage } from "@/components/states/error-page";
import { ErrorState } from "@/components/states/error-state";
import { StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useIdParam } from "@/hooks/use-id-param";
import { ApiError } from "@/lib/api/client";
import {
  countLabel,
  EMPTY,
  formatDate,
  formatDateTime,
  formatPercent,
  formatQuantity,
  formatRatio,
} from "@/lib/format";
import { cn } from "@/lib/utils";

import { useProductForecast, type ProductForecast } from "./api";
import { ConfidenceBadge, ForecastTerm, TrendBadge } from "./labels";

const DAY_MS = 86_400_000;

const toNumber = (value: string | number | null | undefined): number | null =>
  value === null || value === undefined ? null : Number(value);

/** "2026-12-07" → milliseconds at UTC midnight (the API's weeks start on Monday). */
const dayValue = (isoDate: string) => Date.parse(`${isoDate}T00:00:00Z`);

/**
 * One chart point per week, from the first observed week to the last forecast week,
 * without holes: the week in progress (neither observed nor forecast) stays empty.
 * A past forecast puts its prévu next to the observed value, marked « Réel ».
 */
export function forecastPoints(data: ProductForecast): ForecastPoint[] {
  const weeks = new Map<number, ForecastPoint>();
  const at = (isoDate: string): ForecastPoint => {
    const key = dayValue(isoDate);
    let point = weeks.get(key);
    if (!point) {
      point = { label: "", actual: null, predicted: null, lower: null, upper: null };
      weeks.set(key, point);
    }
    return point;
  };
  for (const week of data.history) at(week.period_start).actual = week.actual_qty;
  for (const week of data.past_forecasts) {
    const point = at(week.period_start);
    point.predicted = toNumber(week.predicted_qty);
    point.lower = toNumber(week.lower);
    point.upper = toNumber(week.upper);
    if (week.actual_qty !== null) {
      point.actual = week.actual_qty;
      point.compare = true;
    }
  }
  for (const week of data.forecast) {
    const point = at(week.period_start);
    point.predicted = toNumber(week.predicted_qty);
    point.lower = toNumber(week.lower);
    point.upper = toNumber(week.upper);
  }
  const keys = [...weeks.keys()].sort((a, b) => a - b);
  const first = keys[0];
  const last = keys[keys.length - 1];
  if (first === undefined || last === undefined) return [];
  const points: ForecastPoint[] = [];
  for (let key = first; key <= last; key += 7 * DAY_MS) {
    const date = new Date(key);
    const label = `${String(date.getUTCDate()).padStart(2, "0")}/${String(date.getUTCMonth() + 1).padStart(2, "0")}`;
    const point = weeks.get(key) ?? {
      actual: null,
      predicted: null,
      lower: null,
      upper: null,
    };
    points.push({ ...point, label });
  }
  return points;
}

function chartSummary(data: ProductForecast): string {
  const weeks = data.forecast.length;
  return (
    `Demande hebdomadaire de ${data.product.name} sur ${countLabel(data.history.length, "semaine")}, ` +
    `puis prévision de ${formatQuantity(data.total.predicted_qty)} unités sur ${countLabel(weeks, "semaine")} ` +
    `(${formatQuantity(data.total.lower)} à ${formatQuantity(data.total.upper)}, intervalle à 80 %).`
  );
}

const signed = (value: string | null) => {
  const number = toNumber(value);
  if (number === null) return EMPTY;
  return `${number > 0 ? "+" : number < 0 ? "\u2212" : ""}${formatRatio(Math.abs(number))}`;
};

/** Metrics of the chosen model, each with its plain-French tooltip. */
function MetricsList({ data }: { data: ProductForecast }) {
  const { metrics, naive_metrics: naive } = data;
  return (
    <GroupedList
      tone="muted"
      title={`Mesures en test (${countLabel(metrics.weeks, "semaine")})`}
      footer={
        naive && data.model.name !== "naive"
          ? `Référence naïve : précision ${formatPercent(naive.accuracy)}, WAPE ${formatPercent(naive.wape)}.`
          : undefined
      }
    >
      <GroupedListItem label={<ForecastTerm term="accuracy">Précision</ForecastTerm>}>
        {formatPercent(metrics.accuracy)}
      </GroupedListItem>
      <GroupedListItem label={<ForecastTerm term="wape">WAPE</ForecastTerm>}>
        {formatPercent(metrics.wape)}
      </GroupedListItem>
      <GroupedListItem label={<ForecastTerm term="mae">Écart moyen (MAE)</ForecastTerm>}>
        {metrics.mae === null ? EMPTY : `${formatRatio(metrics.mae)} u./sem.`}
      </GroupedListItem>
      <GroupedListItem label={<ForecastTerm term="rmse">RMSE</ForecastTerm>}>
        {metrics.rmse === null ? EMPTY : `${formatRatio(metrics.rmse)} u./sem.`}
      </GroupedListItem>
      <GroupedListItem label={<ForecastTerm term="bias">Biais</ForecastTerm>}>
        {metrics.bias === null ? EMPTY : `${signed(metrics.bias)} u./sem.`}
      </GroupedListItem>
      <GroupedListItem label={<ForecastTerm term="realized">Précision réalisée</ForecastTerm>}>
        {data.realized_accuracy.weeks > 0
          ? `${formatPercent(data.realized_accuracy.accuracy)} sur ${countLabel(data.realized_accuracy.weeks, "semaine")}`
          : "Pas encore mesurée"}
      </GroupedListItem>
    </GroupedList>
  );
}

/** « Modèle retenu »: the model, the reason in plain French, its metrics and features. */
function ChosenModelPanel({ data }: { data: ProductForecast }) {
  const features = [...data.model.feature_importances]
    .sort((a, b) => Number(b.share) - Number(a.share))
    .slice(0, 5);
  return (
    <Card className="gap-5">
      <CardHeader>
        <CardDescription>Modèle retenu</CardDescription>
        <CardTitle className="text-headline font-bold">{data.model.label}</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        <p className="text-sm text-pretty">{data.model.reason}</p>
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          <span>
            Demande {data.demand_profile_display.toLowerCase()},{" "}
            {countLabel(data.history_weeks, "semaine")} d&apos;historique
          </span>
          {data.model.is_low_confidence ? <ConfidenceBadge low /> : null}
        </div>
        <MetricsList data={data} />
        {features.length > 0 ? (
          <GroupedList tone="muted" title="Facteurs les plus utiles au modèle">
            {features.map((feature) => (
              <GroupedListItem key={feature.feature} label={feature.label}>
                {formatPercent(feature.share)}
              </GroupedListItem>
            ))}
          </GroupedList>
        ) : null}
      </CardContent>
    </Card>
  );
}

/** Best first: WAPE, else (no demand in the test weeks) MAE, as the API chose. */
function byScore(
  a: ProductForecast["candidates"][number],
  b: ProductForecast["candidates"][number],
) {
  const score = (candidate: typeof a) =>
    candidate.wape === null ? Number(candidate.mae) : Number(candidate.wape);
  return score(a) - score(b) || Number(a.mae) - Number(b.mae);
}

function CandidatesCard({ data }: { data: ProductForecast }) {
  const candidates = [...data.candidates].sort(byScore);
  return (
    <Card className="gap-4">
      <CardHeader>
        <CardTitle className="text-headline font-bold">Modèles comparés</CardTitle>
        <CardDescription>
          Chaque modèle a prévu les dernières semaines de l&apos;historique sans les voir ; le plus
          précis est retenu, et la référence naïve gagne en cas d&apos;égalité.
        </CardDescription>
      </CardHeader>
      <CardContent className="px-0">
        <Table className="text-table">
          {/* A short table inside a card: its header does not stick under the top bar. */}
          <TableHeader className="[&_th]:top-auto">
            <TableRow className="hover:bg-transparent">
              <TableHead className="pl-6">Modèle</TableHead>
              <TableHead className="text-right">
                <ForecastTerm term="wape">WAPE</ForecastTerm>
              </TableHead>
              <TableHead className="text-right">
                <ForecastTerm term="mae">MAE</ForecastTerm>
              </TableHead>
              <TableHead className="text-right">
                <ForecastTerm term="rmse">RMSE</ForecastTerm>
              </TableHead>
              <TableHead className="pr-6 text-right">
                <ForecastTerm term="bias">Biais</ForecastTerm>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {candidates.map((candidate) => (
              <TableRow
                key={candidate.model_name}
                className={cn(candidate.selected && "bg-muted/60 font-medium")}
              >
                <TableCell className="pl-6">
                  <span className="inline-flex items-center gap-2">
                    {candidate.label}
                    {candidate.selected ? <StatusBadge tone="info">Retenu</StatusBadge> : null}
                  </span>
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {formatPercent(candidate.wape)}
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {formatRatio(candidate.mae)}
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {formatRatio(candidate.rmse)}
                </TableCell>
                <TableCell className="pr-6 text-right tabular-nums">
                  {signed(candidate.bias)}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

function TrendCard({ data }: { data: ProductForecast }) {
  return (
    <Card className="gap-4">
      <CardHeader>
        <CardTitle className="text-headline font-bold">Tendance et saisonnalité</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-4 text-sm">
        <div className="flex flex-col gap-1.5">
          <TrendBadge direction={data.trend.direction} />
          <p className="text-pretty">{data.trend.label}</p>
        </div>
        <p className="text-pretty">{data.seasonality.label}</p>
      </CardContent>
    </Card>
  );
}

function ForecastSkeleton() {
  return (
    <div className="grid items-start gap-6 lg:grid-cols-3" aria-hidden>
      <div className="flex flex-col gap-6 lg:col-span-2">
        <Skeleton className="h-[30rem] rounded-xl" />
        <Skeleton className="h-80 rounded-xl" />
      </div>
      <div className="flex flex-col gap-6">
        <Skeleton className="h-[36rem] rounded-xl" />
        <Skeleton className="h-48 rounded-xl" />
      </div>
    </div>
  );
}

/**
 * Everything about one product's forecast: the chart (history, forecast and its 80 %
 * band, real values over past forecasts), the chosen model and why, its metrics, the
 * compared candidates, trend and seasonality, and the « Estimation » disclaimer.
 */
export function ProductForecastContent({ productId }: { productId: number }) {
  const query = useProductForecast(productId);

  if (query.error instanceof ApiError && query.error.status === 404) {
    return (
      <Card>
        <EmptyState
          icon={TrendingUp}
          title="Pas encore de prévision pour ce produit"
          description="Elle sera calculée à la prochaine analyse : chaque nuit, ou lancée par un administrateur depuis Analyses."
          action={
            <Button variant="outline" asChild>
              <Link href="/analyses">Voir les analyses</Link>
            </Button>
          }
        />
      </Card>
    );
  }
  if (query.isError) {
    return (
      <Card>
        <ErrorState onRetry={() => void query.refetch()} />
      </Card>
    );
  }
  if (query.isPending) return <ForecastSkeleton />;

  const data = query.data;
  const weeks = data.forecast.length;
  const first = data.forecast[0];
  const last = data.forecast[weeks - 1];
  return (
    <div className="grid items-start gap-6 lg:grid-cols-3">
      <div className="flex min-w-0 flex-col gap-6 lg:col-span-2">
        <Card className="gap-4">
          <CardHeader>
            <CardTitle className="text-headline font-bold">Demande hebdomadaire</CardTitle>
            <CardDescription>
              {first && last
                ? `Prévision du ${formatDate(first.period_start)} au ${formatDate(dayValue(last.period_start) + 6 * DAY_MS)}`
                : "Historique de la demande"}
              {data.run_finished_at ? (
                <>
                  {" · "}
                  <Link
                    href={`/analyses?execution=${data.run_id}`}
                    className="text-link underline underline-offset-2"
                  >
                    calculée le {formatDateTime(data.run_finished_at)}
                  </Link>
                </>
              ) : null}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <ForecastChart
              points={forecastPoints(data)}
              summary={chartSummary(data)}
              height={280}
            />
            <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
              <p className="text-sm text-muted-foreground">
                <ForecastTerm term="expected">Demande prévue</ForecastTerm> sur{" "}
                {countLabel(weeks, "semaine")}
              </p>
              <p className="text-xl font-bold tabular-nums">
                {formatQuantity(data.total.predicted_qty)} unités
              </p>
              <p className="text-sm text-muted-foreground tabular-nums">
                {formatQuantity(data.total.lower)} à {formatQuantity(data.total.upper)} (
                <ForecastTerm term="interval">intervalle à 80 %</ForecastTerm>)
              </p>
            </div>
            <p className="flex items-start gap-2 text-xs text-pretty text-muted-foreground">
              <StatusBadge tone="neutral" className="shrink-0">
                Estimation
              </StatusBadge>
              <span>{data.disclaimer}</span>
            </p>
          </CardContent>
        </Card>
        <CandidatesCard data={data} />
      </div>
      <div className="flex min-w-0 flex-col gap-6">
        <ChosenModelPanel data={data} />
        <TrendCard data={data} />
      </div>
    </div>
  );
}

/** `/previsions/[id]`: the forecast page of one product. */
export function ProductForecastView() {
  const productId = useIdParam();
  const query = useProductForecast(productId);

  if (productId === null) {
    return (
      <ErrorPage
        code={404}
        title="Produit introuvable"
        description="Ce produit n'existe pas. Revenez aux prévisions pour le retrouver."
        action={{ label: "Voir les prévisions", href: "/previsions" }}
      />
    );
  }
  const product = query.data?.product;
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={product?.name ?? "Prévisions du produit"}
        breadcrumbs={[
          { label: "Prévisions", href: "/previsions" },
          { label: product?.reference ?? "Produit" },
        ]}
        description={
          product ? (
            <span className="inline-flex flex-wrap items-center gap-2">
              <span className="font-mono text-sm">{product.reference}</span>
              {product.category} · stock actuel {formatQuantity(product.quantity)}
            </span>
          ) : (
            "Demande prévue, modèle retenu et précision."
          )
        }
        actions={
          <Button variant="outline" asChild>
            <Link href={`/produits/${productId}`}>Voir la fiche produit</Link>
          </Button>
        }
      />
      <ProductForecastContent productId={productId} />
    </div>
  );
}
