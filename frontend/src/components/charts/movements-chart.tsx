"use client";

import type { ChartData } from "chart.js";
import { Bar } from "react-chartjs-2";

import { ChartFrame } from "./chart-frame";
import { baseOptions, useChartTheme, type ChartSurface, type AxisTitles } from "./theme";

/** Stock movements per period: entrées (teal) vs sorties (zinc). */
export function MovementsChart({
  labels,
  entries,
  exits,
  summary,
  surface = "default",
  height,
  titles = { x: "Semaine", y: "Unités" },
}: {
  labels: string[];
  entries: number[];
  exits: number[];
  summary: string;
  /** `featured` inside the plum featured card. */
  surface?: ChartSurface;
  height?: number;
  /** Axis titles with units; the defaults suit weekly data. */
  titles?: AxisTitles;
}) {
  const theme = useChartTheme(surface);
  if (!theme) return <ChartFrame ready={false} summary={summary} height={height} />;

  // Thin pill bars: lime entries, lavender exits.
  const bar = { maxBarThickness: 10, categoryPercentage: 0.6, barPercentage: 0.8 };
  const data: ChartData<"bar", number[], string> = {
    labels,
    datasets: [
      {
        label: "Entrées",
        data: entries,
        // Bright lime with a deep-lime outline, so the bar keeps 3:1 on a white card.
        backgroundColor: theme.limeFill,
        borderColor: theme.lime,
        borderWidth: theme.limeFill === theme.lime ? 0 : 1.5,
        ...bar,
      },
      { label: "Sorties", data: exits, backgroundColor: theme.primary, ...bar },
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
