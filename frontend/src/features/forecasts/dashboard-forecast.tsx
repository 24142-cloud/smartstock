"use client";

import Link from "next/link";

import { ErrorState } from "@/components/states/error-state";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import type { Schemas } from "@/lib/api/client";
import {
  countLabel,
  formatCompactCurrency,
  formatDate,
  formatPercent,
  formatQuantity,
} from "@/lib/format";
import { cn } from "@/lib/utils";

import { ForecastTerm } from "./labels";

type DashboardForecast = Schemas["DashboardForecast"];

function Figure({
  label,
  value,
  hint,
  tone = "default",
}: {
  label: React.ReactNode;
  value: string;
  hint: React.ReactNode;
  tone?: "default" | "danger";
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <p className="text-sm font-medium text-muted-foreground">{label}</p>
      <p
        data-numeric
        className={cn(
          "text-kpi font-bold whitespace-nowrap tabular-nums",
          tone === "danger" && "text-destructive",
        )}
      >
        {value}
      </p>
      <p className="text-xs leading-4 text-pretty text-muted-foreground">{hint}</p>
    </div>
  );
}

/** « +12 % » / « −6 % » against the last weeks (the API gives the ratio). */
function changeLabel(change: string | null): string | null {
  if (change === null) return null;
  const value = Number(change);
  const text = formatPercent(Math.abs(value));
  return value >= 0 ? `+${text}` : `\u2212${text}`;
}

/**
 * Dashboard « Prévisions — N prochaines semaines »: expected demand against the last
 * weeks, accuracy of the latest run against the naive baseline, and the number of
 * products that should run out before their next delivery (listed in « À traiter »).
 */
export function DashboardForecastCard({
  forecast,
  loading,
  isError,
  onRetry,
}: {
  forecast: DashboardForecast | null | undefined;
  loading: boolean;
  isError: boolean;
  onRetry: () => void;
}) {
  const weeks = forecast?.weeks ?? 4;
  return (
    <Card role="region" aria-labelledby="previsions-titre">
      <CardHeader className="grid-cols-[1fr_auto] items-center">
        <div className="flex flex-col gap-1.5">
          <CardTitle>
            <h2 id="previsions-titre">Prévisions — {weeks} prochaines semaines</h2>
          </CardTitle>
          <CardDescription>
            {forecast
              ? `Du ${formatDate(forecast.period_start)} au ${formatDate(forecast.period_end)}, estimation de la demande à partir de l'historique.`
              : "Demande attendue d'après l'historique des ventes et de l'usage interne."}
          </CardDescription>
        </div>
        <Button variant="outline" asChild>
          <Link href="/previsions">Voir les prévisions</Link>
        </Button>
      </CardHeader>
      <CardContent>
        {isError && !forecast ? (
          <ErrorState className="py-10" onRetry={onRetry} />
        ) : loading ? (
          <div className="grid gap-6 md:grid-cols-3" aria-hidden>
            {[0, 1, 2].map((index) => (
              <div key={index} className="flex flex-col gap-1.5">
                <Skeleton className="h-5 w-40" />
                <Skeleton className="h-10 w-32" />
                <Skeleton className="h-4 w-48" />
              </div>
            ))}
          </div>
        ) : !forecast ? (
          <p className="text-sm text-muted-foreground">
            Les prévisions n&apos;ont pas encore été calculées : elles le sont chaque nuit, ou
            depuis{" "}
            <Link href="/analyses" className="text-link underline underline-offset-2">
              Analyses
            </Link>
            .
          </p>
        ) : (
          <div className="grid gap-6 md:grid-cols-3">
            <Figure
              label="Demande attendue"
              value={formatCompactCurrency(forecast.expected_value)}
              hint={
                `${formatQuantity(forecast.expected_qty)} unités` +
                (changeLabel(forecast.change_pct)
                  ? `, ${changeLabel(forecast.change_pct)} par rapport aux ${weeks} dernières semaines (${formatCompactCurrency(forecast.last_weeks_value)}).`
                  : ".")
              }
            />
            <Figure
              label={
                <ForecastTerm term="accuracy">Précision de la dernière prévision</ForecastTerm>
              }
              value={formatPercent(forecast.accuracy)}
              hint={
                forecast.naive_accuracy === null
                  ? "Mesurée en testant les modèles sur les dernières semaines."
                  : `Référence naïve : ${formatPercent(forecast.naive_accuracy)}.`
              }
            />
            <Figure
              label="Risque de rupture avant livraison"
              value={formatQuantity(forecast.stockout_risk_count)}
              tone={forecast.stockout_risk_count > 0 ? "danger" : "default"}
              hint={
                forecast.stockout_risk_count > 0
                  ? `${countLabel(forecast.stockout_risk_count, "produit")} dont le stock devrait s'épuiser avant la prochaine livraison : voir « À traiter ».`
                  : "Aucun produit ne devrait manquer avant sa prochaine livraison."
              }
            />
          </div>
        )}
      </CardContent>
    </Card>
  );
}
