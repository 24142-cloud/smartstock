"use client";

import type { ChartData, ChartOptions } from "chart.js";
import { Line } from "react-chartjs-2";

import { ChartFrame } from "./chart-frame";
import { formatNumber } from "@/lib/format";

import { baseOptions, useChartTheme, type ChartSurface, withAlpha, type AxisTitles } from "./theme";

export type ForecastPoint = {
  /** Axis label of the week (« 16/03 »). */
  label: string;
  /** Observed demand (history and past forecast weeks); null for weeks not over yet. */
  actual: number | null;
  predicted: number | null;
  lower: number | null;
  upper: number | null;
  /** A week that was forecast and is now over: its actual value is marked « Réel ». */
  compare?: boolean;
};

/**
 * Weekly demand: history (solid), forecast (dashed lime) inside its 80 % interval, and
 * the actual values of the weeks that were forecast (points), so prévu and réel compare.
 * A week without a value (the week in progress) leaves a gap in the observed line.
 */
export function ForecastChart({
  points,
  summary,
  surface = "default",
  height,
  titles = { x: "Semaine du", y: "Unités par semaine" },
}: {
  points: ForecastPoint[];
  summary: string;
  /** `featured` inside the plum featured card. */
  surface?: ChartSurface;
  height?: number;
  /** Axis titles with units; the defaults suit weekly forecasts. */
  titles?: AxisTitles;
}) {
  const theme = useChartTheme(surface);
  if (!theme) return <ChartFrame ready={false} summary={summary} height={height} />;

  const data: ChartData<"line", (number | null)[], string> = {
    labels: points.map((point) => point.label),
    datasets: [
      {
        label: "Demande observée",
        data: points.map((point) => point.actual),
        // The main series: blue, with a very soft area fill.
        borderColor: theme.primary,
        backgroundColor: withAlpha(theme.primary, 0.08),
        fill: "origin",
      },
      {
        label: "Borne basse",
        data: points.map((point) => point.lower),
        borderColor: "transparent",
        pointRadius: 0,
        pointHoverRadius: 0,
        fill: false,
        spanGaps: true,
      },
      {
        label: "Intervalle 80 %",
        data: points.map((point) => point.upper),
        borderColor: "transparent",
        backgroundColor: theme.band,
        pointRadius: 0,
        pointHoverRadius: 0,
        fill: "-1",
        spanGaps: true,
      },
      {
        label: "Prévision",
        data: points.map((point) => point.predicted),
        // The forecast in lime, dashed, inside its 80 % band.
        borderColor: theme.lime,
        backgroundColor: theme.lime,
        borderDash: [6, 5],
        pointRadius: 0,
        // Joins past forecasts to the next ones over the week in progress.
        spanGaps: true,
      },
      {
        label: "Réel",
        data: points.map((point) => (point.compare ? point.actual : null)),
        borderColor: theme.actual,
        backgroundColor: theme.actual,
        showLine: false,
        pointRadius: 3,
        pointHoverRadius: 4,
      },
    ],
  };
  const options = baseOptions<"line">(theme, titles);
  const legend = options.plugins?.legend;
  if (legend?.labels) {
    legend.labels.filter = (item) => item.text !== "Borne basse";
  }
  const tooltip = options.plugins?.tooltip;
  if (tooltip) {
    tooltip.filter = (item) => item.dataset.label !== "Borne basse" && item.raw !== null;
    tooltip.callbacks = {
      ...tooltip.callbacks,
      label: (item) => {
        if (item.dataset.label === "Intervalle 80 %") {
          const lower = points[item.dataIndex]?.lower;
          return `Intervalle 80 % : ${formatNumber(lower)} à ${formatNumber(item.parsed.y)}`;
        }
        return `${item.dataset.label} : ${formatNumber(item.parsed.y)}`;
      },
    };
  }

  return (
    <ChartFrame ready summary={summary} height={height}>
      <Line data={data} options={options as ChartOptions<"line">} aria-label={summary} role="img" />
    </ChartFrame>
  );
}
