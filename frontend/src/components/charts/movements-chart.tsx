"use client";

import type { ChartData } from "chart.js";
import { Bar } from "react-chartjs-2";

import { ChartFrame } from "./chart-frame";
import { baseOptions, useChartTheme, type AxisTitles } from "./theme";

/** Stock movements per period: entrées (teal) vs sorties (zinc). */
export function MovementsChart({
  labels,
  entries,
  exits,
  summary,
  height,
  titles = { x: "Semaine", y: "Unités" },
}: {
  labels: string[];
  entries: number[];
  exits: number[];
  summary: string;
  height?: number;
  /** Axis titles with units; the defaults suit weekly data. */
  titles?: AxisTitles;
}) {
  const theme = useChartTheme();
  if (!theme) return <ChartFrame ready={false} summary={summary} height={height} />;

  const bar = { borderRadius: 3, maxBarThickness: 16, categoryPercentage: 0.7, barPercentage: 0.9 };
  const data: ChartData<"bar", number[], string> = {
    labels,
    datasets: [
      { label: "Entrées", data: entries, backgroundColor: theme.primary, ...bar },
      { label: "Sorties", data: exits, backgroundColor: theme.baseline, ...bar },
    ],
  };

  return (
    <ChartFrame ready summary={summary} height={height}>
      <Bar
        data={data}
        options={baseOptions<"bar">(theme, titles)}
        aria-label={summary}
        role="img"
      />
    </ChartFrame>
  );
}
