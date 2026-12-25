"use client";

import type { ChartData, ChartOptions } from "chart.js";
import { Line } from "react-chartjs-2";

import { formatDate, formatQuantity } from "@/lib/format";

import { ChartFrame } from "./chart-frame";
import { baseOptions, useChartTheme, withAlpha } from "./theme";

export type SimulationPoint = { date: string; recommended: number; current: number };

/** « 2026-12-14 » → « 14/12 ». */
function shortDay(day: string) {
  return formatDate(`${day}T12:00:00Z`).slice(0, 5);
}

/**
 * The end-of-day stock of the policy simulation: the recommended policy (lavender, soft
 * fill) against the current threshold (plum dashed), drawn as steps like the stock-level
 * chart. A day at zero is a stock-out day.
 */
export function SimulationChart({
  points,
  summary,
  height = 240,
}: {
  points: SimulationPoint[];
  summary: string;
  height?: number;
}) {
  const theme = useChartTheme();
  if (!theme) return <ChartFrame ready={false} summary={summary} height={height} />;

  const data: ChartData<"line", number[], string> = {
    labels: points.map((point) => shortDay(point.date)),
    datasets: [
      {
        label: "Politique recommandée",
        data: points.map((point) => point.recommended),
        borderColor: theme.primary,
        backgroundColor: withAlpha(theme.primary, 0.1),
        fill: "origin",
        stepped: "before",
      },
      {
        label: "Seuil actuel",
        data: points.map((point) => point.current),
        borderColor: theme.actual,
        backgroundColor: theme.actual,
        borderDash: [6, 4],
        borderWidth: 2,
        stepped: "before",
      },
    ],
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
  const x = options.scales?.x;
  if (x && "ticks" in x && x.ticks) {
    x.ticks = { ...x.ticks, maxTicksLimit: 7, maxRotation: 0 };
  }

  return (
    <ChartFrame ready summary={summary} height={height}>
      <Line data={data} options={options as ChartOptions<"line">} aria-label={summary} role="img" />
    </ChartFrame>
  );
}
