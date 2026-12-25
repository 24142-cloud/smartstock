"use client";

import type { ChartData, ChartOptions } from "chart.js";
import { Bar } from "react-chartjs-2";

import { formatDateTime, formatQuantity } from "@/lib/format";

import { ChartFrame } from "./chart-frame";
import { baseOptions, useChartTheme } from "./theme";

export type MovementBar = {
  id: number;
  occurredAt: string;
  /** Signed change of stock: entries above zero, exits below. */
  delta: number;
  label: string;
  highlighted: boolean;
};

/**
 * The product's movements around an anomaly, one thin bar per movement in time order
 * (entries up, exits down), lavender, the anomaly's own movements in coral.
 */
export function AnomalyMovementsChart({
  bars,
  summary,
  height = 220,
}: {
  bars: MovementBar[];
  summary: string;
  height?: number;
}) {
  const theme = useChartTheme();
  if (!theme) return <ChartFrame ready={false} summary={summary} height={height} />;

  const colors = bars.map((bar) => (bar.highlighted ? theme.alert : theme.primary));
  const data: ChartData<"bar", number[], string> = {
    labels: bars.map((bar) => formatDateTime(bar.occurredAt).slice(0, 5)),
    datasets: [
      {
        label: "Variation du stock",
        data: bars.map((bar) => bar.delta),
        backgroundColor: colors,
        hoverBackgroundColor: colors,
        borderRadius: 2,
        barThickness: 6,
        minBarLength: 2,
      },
    ],
  };

  const options = baseOptions<"bar">(theme, { y: "Unités (entrées + / sorties −)" });
  if (options.plugins) {
    options.plugins.legend = { display: false };
    const tooltip = options.plugins.tooltip;
    if (tooltip) {
      tooltip.callbacks = {
        ...tooltip.callbacks,
        title: (items) => {
          const bar = bars[items[0]?.dataIndex ?? 0];
          return bar ? formatDateTime(bar.occurredAt) : "";
        },
        label: (item) => {
          const bar = bars[item.dataIndex];
          if (!bar) return "";
          const sign = bar.delta > 0 ? "+" : bar.delta < 0 ? "−" : "";
          const text = `${bar.label} : ${sign}${formatQuantity(Math.abs(bar.delta))}`;
          return bar.highlighted ? `${text} (anomalie)` : text;
        },
      };
    }
  }
  const x = options.scales?.x;
  if (x && "ticks" in x && x.ticks) {
    x.ticks = { ...x.ticks, maxTicksLimit: 8, maxRotation: 0, autoSkip: true };
  }

  return (
    <ChartFrame ready summary={summary} height={height}>
      <Bar data={data} options={options as ChartOptions<"bar">} aria-label={summary} role="img" />
    </ChartFrame>
  );
}
