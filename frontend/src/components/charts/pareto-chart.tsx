"use client";

import type { ChartData, ChartOptions } from "chart.js";
import { Chart } from "react-chartjs-2";

import {
  CURRENCY,
  forCanvas,
  formatCompactCurrency,
  formatCurrency,
  formatPercent,
} from "@/lib/format";

import { ChartFrame } from "./chart-frame";
import { axisTitle, baseOptions, useChartTheme, type ChartSurface } from "./theme";

export type ParetoItem = { label: string; value: number };

/** Consumption value per product (bars, descending) + cumulative share with 80 % / 95 % guides. */
export function ParetoChart({
  items,
  summary,
  surface = "default",
  height,
}: {
  items: ParetoItem[];
  summary: string;
  /** `featured` inside the plum featured card. */
  surface?: ChartSurface;
  height?: number;
}) {
  const theme = useChartTheme(surface);
  if (!theme) return <ChartFrame ready={false} summary={summary} height={height} />;

  const sorted = [...items].sort((a, b) => b.value - a.value);
  const total = sorted.reduce((sum, item) => sum + item.value, 0);
  const runningTotals = sorted.reduce<number[]>(
    (totals, item) => [...totals, (totals.at(-1) ?? 0) + item.value],
    [],
  );
  const cumulative = runningTotals.map((value) => (total === 0 ? 0 : (value / total) * 100));
  // ABC class of each bar from the cumulative share before it: A up to 80 %, B up to 95 %.
  const classes = cumulative.map((_, index) => {
    const before = index === 0 ? 0 : (cumulative[index - 1] ?? 0);
    return before < 80 ? "A" : before < 95 ? "B" : "C";
  });
  const guide = (value: number, label: string) => ({
    type: "line" as const,
    label,
    data: sorted.map(() => value),
    yAxisID: "share",
    borderColor: theme.baseline,
    borderWidth: 1,
    borderDash: [4, 4],
    pointRadius: 0,
    pointHitRadius: 0,
  });

  const data: ChartData<"bar" | "line", number[], string> = {
    labels: sorted.map((item) => item.label),
    datasets: [
      {
        type: "line",
        label: "Part cumulée",
        data: cumulative,
        yAxisID: "share",
        borderColor: theme.actual,
        backgroundColor: theme.actual,
        pointHoverBorderColor: theme.actual,
        order: 0,
      },
      guide(80, "Seuil A (80 %)"),
      guide(95, "Seuil B (95 %)"),
      {
        type: "bar",
        label: "Valeur consommée",
        data: sorted.map((item) => item.value),
        yAxisID: "y",
        // Bars by class: A lavender, B lime, C pale lavender (the guides mark the limits).
        backgroundColor: classes.map((group) =>
          group === "A" ? theme.primary : group === "B" ? theme.limeFill : theme.baseline,
        ),
        // B bars: bright lime with a deep-lime outline (3:1 on a white card).
        borderColor: classes.map((group) => (group === "B" ? theme.lime : "transparent")),
        borderWidth: classes.map((group) =>
          group === "B" && theme.limeFill !== theme.lime ? 1.5 : 0,
        ),
        categoryPercentage: 0.8,
        barPercentage: 0.7,
        order: 1,
      },
    ],
  };

  const base = baseOptions<"bar">(theme);
  const options = {
    ...base,
    plugins: {
      ...base.plugins,
      tooltip: {
        ...base.plugins?.tooltip,
        filter: (item: { dataset: { label?: string } }) => !item.dataset.label?.startsWith("Seuil"),
        callbacks: {
          label: (item: { dataset: { label?: string }; parsed: { y: number } }) =>
            item.dataset.label === "Part cumulée"
              ? forCanvas(`Part cumulée : ${formatPercent(item.parsed.y / 100)}`)
              : forCanvas(`${item.dataset.label} : ${formatCurrency(item.parsed.y)}`),
        },
      },
    },
    scales: {
      x: {
        ...base.scales?.x,
        ticks: { ...base.scales?.x?.ticks, display: false },
        title: axisTitle(theme, "Produits, du plus au moins consommé"),
      },
      y: {
        ...base.scales?.y,
        ticks: {
          ...base.scales?.y?.ticks,
          callback: (value: string | number) => forCanvas(formatCompactCurrency(Number(value))),
        },
        title: axisTitle(theme, `Valeur consommée (${CURRENCY})`),
      },
      share: {
        position: "right",
        min: 0,
        max: 100,
        grid: { display: false },
        border: { display: false },
        ticks: {
          color: theme.text,
          font: { size: 12 },
          stepSize: 20,
          callback: (value: string | number) => forCanvas(formatPercent(Number(value) / 100)),
        },
        title: axisTitle(theme, "Part cumulée (%)"),
      },
    },
  } as ChartOptions<"bar" | "line">;

  return (
    <ChartFrame ready summary={summary} height={height}>
      <Chart type="bar" data={data} options={options} aria-label={summary} role="img" />
    </ChartFrame>
  );
}
