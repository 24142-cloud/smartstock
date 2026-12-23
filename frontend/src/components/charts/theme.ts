"use client";

import {
  BarController,
  BarElement,
  CategoryScale,
  Chart,
  Filler,
  Legend,
  LinearScale,
  LineController,
  LineElement,
  PointElement,
  Tooltip,
  type ChartOptions,
  type ChartType,
  type TooltipItem,
} from "chart.js";
import { useTheme } from "next-themes";
import { useEffect, useState } from "react";

import { forCanvas, formatNumber } from "@/lib/format";

// Registered once for the whole app (tree-shaken Chart.js: only what the charts use).
Chart.register(
  BarController,
  BarElement,
  CategoryScale,
  Filler,
  Legend,
  LinearScale,
  LineController,
  LineElement,
  PointElement,
  Tooltip,
);

/** Chart colors, read from the design tokens of the active theme (globals.css). */
export type ChartTheme = {
  /** Main series, forecast, 80 % interval (teal). */
  primary: string;
  /** Comparison / baseline (zinc). */
  baseline: string;
  /** Actual values (zinc-900 / zinc-100). */
  actual: string;
  /** Seuil minimal (amber-500). */
  threshold: string;
  grid: string;
  text: string;
  surface: string;
  border: string;
  foreground: string;
  fontFamily: string;
};

function readTheme(): ChartTheme {
  const style = getComputedStyle(document.documentElement);
  const token = (name: string) => style.getPropertyValue(name).trim();
  return {
    primary: token("--chart-1"),
    baseline: token("--chart-2"),
    actual: token("--chart-3"),
    threshold: token("--chart-4"),
    grid: token("--chart-5"),
    text: token("--muted-foreground"),
    surface: token("--popover"),
    border: token("--border"),
    foreground: token("--foreground"),
    fontFamily: getComputedStyle(document.body).fontFamily,
  };
}

/**
 * The chart theme of the current light / dark mode. `null` until mounted (the canvas is
 * client-only): render a skeleton of the same height meanwhile.
 */
export function useChartTheme(): ChartTheme | null {
  const { resolvedTheme } = useTheme();
  const [theme, setTheme] = useState<ChartTheme | null>(null);

  useEffect(() => {
    // Wait one frame so next-themes has applied the class on <html>.
    const frame = requestAnimationFrame(() => {
      const next = readTheme();
      Chart.defaults.font.family = next.fontFamily;
      setTheme(next);
    });
    return () => cancelAnimationFrame(frame);
  }, [resolvedTheme]);

  return theme;
}

/** `#0d9488` + 0.12 → `rgba(13, 148, 136, 0.12)`. Accepts `rgb()` tokens unchanged. */
export function withAlpha(color: string, alpha: number): string {
  const hex = color.replace("#", "");
  if (!/^[0-9a-f]{6}$/i.test(hex)) return color;
  const [r, g, b] = [0, 2, 4].map((start) => Number.parseInt(hex.slice(start, start + 2), 16));
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

/** « Prévision : 1 250 » — French tooltip line. */
export function tooltipLabel<T extends ChartType>(
  item: TooltipItem<T>,
  format: (value: number) => string = formatNumber,
): string {
  const value = typeof item.parsed === "number" ? item.parsed : (item.parsed as { y: number }).y;
  const label = (item.dataset as { label?: string }).label ?? "";
  return forCanvas(`${label} : ${format(value)}`);
}

/** Axis titles: what the axis measures, with its unit (« Unités par semaine »). */
export type AxisTitles = { x?: string; y?: string };

/** A muted 12 px axis title, or nothing. */
export function axisTitle(theme: ChartTheme, text: string | undefined) {
  return text
    ? { display: true, text, color: theme.text, font: { size: 12 }, padding: { top: 6, bottom: 2 } }
    : { display: false };
}

/** Options shared by every chart: fonts, colors, grid, legend, tooltip and axis titles. */
export function baseOptions<T extends ChartType>(
  theme: ChartTheme,
  titles: AxisTitles = {},
): ChartOptions<T> {
  return {
    responsive: true,
    maintainAspectRatio: false,
    locale: "fr-FR",
    animation: { duration: 200 },
    interaction: { mode: "index", intersect: false },
    layout: { padding: { top: 4 } },
    plugins: {
      legend: {
        position: "top",
        align: "start",
        labels: {
          color: theme.text,
          boxWidth: 8,
          boxHeight: 8,
          usePointStyle: true,
          pointStyle: "rectRounded",
          padding: 16,
          font: { size: 12 },
        },
      },
      tooltip: {
        backgroundColor: theme.surface,
        borderColor: theme.border,
        borderWidth: 1,
        titleColor: theme.foreground,
        bodyColor: theme.foreground,
        titleFont: { size: 12, weight: 600 },
        bodyFont: { size: 12 },
        padding: 10,
        cornerRadius: 6,
        boxWidth: 8,
        boxHeight: 8,
        boxPadding: 4,
        usePointStyle: true,
        callbacks: { label: (item) => tooltipLabel(item) },
      },
    },
    scales: {
      x: {
        grid: { display: false },
        border: { color: theme.border },
        ticks: { color: theme.text, font: { size: 12 }, maxRotation: 0, autoSkipPadding: 12 },
        title: axisTitle(theme, titles.x),
      },
      y: {
        beginAtZero: true,
        grid: { color: theme.grid },
        border: { display: false },
        ticks: {
          color: theme.text,
          font: { size: 12 },
          padding: 8,
          callback: (value) => forCanvas(formatNumber(Number(value))),
        },
        title: axisTitle(theme, titles.y),
      },
    },
  } as ChartOptions<T>;
}
