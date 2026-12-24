"use client";

import type { ChartData, ChartOptions } from "chart.js";
import { Line } from "react-chartjs-2";

import { formatDate, formatQuantity } from "@/lib/format";

import { ChartFrame } from "./chart-frame";
import { baseOptions, useChartTheme, withAlpha } from "./theme";

export type StockLevelPoint = { date: string; quantity: number };

/** « 2026-12-14 » → « 14/12 ». */
function shortDay(day: string) {
  return formatDate(`${day}T12:00:00Z`).slice(0, 5);
}

/**
 * End-of-day stock (lavender, soft fill) with the seuil minimal (amber dashed) and,
 * once replenishment runs, the point de commande (plum dashed). The level is drawn as
 * steps: the stock holds between two movements, it does not slide.
 */
export function StockLevelChart({
  points,
  minThreshold,
  reorderPoint,
  summary,
  height = 280,
}: {
  points: StockLevelPoint[];
  minThreshold: number;
  reorderPoint?: number | null;
  summary: string;
  height?: number;
}) {
  const theme = useChartTheme();
  if (!theme) return <ChartFrame ready={false} summary={summary} height={height} />;

  const flat = (value: number) => points.map(() => value);
  // A product created today has one day of history: a line needs two points, so that
  // day is drawn as a dot and the thresholds as short dashes.
  const single = points.length === 1;
  const datasets: ChartData<"line", number[], string>["datasets"] = [
    {
      label: "Stock",
      data: points.map((point) => point.quantity),
      borderColor: theme.primary,
      backgroundColor: withAlpha(theme.primary, 0.08),
      fill: "origin",
      stepped: "before",
      ...(single ? { pointRadius: 5, pointBackgroundColor: theme.primary } : {}),
    },
    {
      label: "Seuil minimal",
      data: flat(minThreshold),
      borderColor: theme.threshold,
      backgroundColor: theme.threshold,
      borderDash: [6, 5],
      borderWidth: 2,
      pointHoverRadius: 0,
      ...(single ? { pointStyle: "line" as const, pointRadius: 14, pointBorderWidth: 2 } : {}),
    },
  ];
  if (reorderPoint !== null && reorderPoint !== undefined) {
    datasets.push({
      label: "Point de commande",
      data: flat(reorderPoint),
      borderColor: theme.actual,
      backgroundColor: theme.actual,
      borderDash: [2, 4],
      borderWidth: 2,
      pointHoverRadius: 0,
      ...(single ? { pointStyle: "line" as const, pointRadius: 14, pointBorderWidth: 2 } : {}),
    });
  }
  const data: ChartData<"line", number[], string> = {
    labels: points.map((point) => shortDay(point.date)),
    datasets,
  };

  const options = baseOptions<"line">(theme, { y: "Unités en stock" });
  const tooltip = options.plugins?.tooltip;
  if (tooltip) {
    tooltip.callbacks = {
      ...tooltip.callbacks,
      title: (items) => {
        const point = points[items[0]?.dataIndex ?? 0];
        return point ? formatDate(`${point.date}T12:00:00Z`) : "";
      },
      label: (item) => `${item.dataset.label} : ${formatQuantity(item.parsed.y)}`,
    };
  }

  return (
    <ChartFrame ready summary={summary} height={height}>
      <Line data={data} options={options as ChartOptions<"line">} aria-label={summary} role="img" />
    </ChartFrame>
  );
}
