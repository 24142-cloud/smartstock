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
  type Plugin,
  type TooltipItem,
} from "chart.js";
import { useTheme } from "next-themes";
import { useEffect, useState } from "react";

import { formatNumber } from "@/lib/format";

/**
 * A soft vertical glow behind the hovered column: a lavender band fading upwards, so the
 * highlighted point and its pill tooltip stand out. Off with `plugins.hoverGlow: false`.
 */
const hoverGlow: Plugin = {
  id: "hoverGlow",
  beforeDatasetsDraw(chart, _args, options: { color?: string; disabled?: boolean }) {
    const active = chart.tooltip?.getActiveElements() ?? [];
    const first = active[0];
    if (options.disabled || !options.color || !first) return;
    const { ctx, chartArea } = chart;
    const x = first.element.x;
    const width = 28;
    const gradient = ctx.createLinearGradient(0, chartArea.top, 0, chartArea.bottom);
    gradient.addColorStop(0, withAlpha(options.color, 0));
    gradient.addColorStop(1, withAlpha(options.color, 0.22));
    ctx.save();
    ctx.fillStyle = gradient;
    ctx.beginPath();
    ctx.roundRect(x - width / 2, chartArea.top, width, chartArea.bottom - chartArea.top, 14);
    ctx.fill();
    ctx.restore();
  },
};

// Registered once for the whole app (tree-shaken Chart.js: only what the charts use).
Chart.register(
  hoverGlow,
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
  /** Main series, forecast, 80 % interval (lavender). */
  primary: string;
  /** Lime lines and bar borders (deep lime in light mode: 3:1 on white). */
  lime: string;
  /** Lime bar fill (always the bright lime; the deep-lime border keeps it visible). */
  limeFill: string;
  /** Comparison / baseline / least important bars (pale lavender). */
  baseline: string;
  /** Actual values (plum / near white). */
  actual: string;
  /** Seuil minimal (amber). */
  threshold: string;
  /** What a chart points out as a problem: the movements of an anomaly (coral). */
  alert: string;
  /** The hover glow (lavender). */
  glow: string;
  /** The 80 % interval band around the forecast. */
  band: string;
  /** Pill tooltip: plum with white text (light lavender with plum text in dark). */
  tooltip: string;
  tooltipText: string;
  grid: string;
  text: string;
  surface: string;
  border: string;
  foreground: string;
  fontFamily: string;
};

/** Where the chart sits: a white card, or the plum featured card. */
export type ChartSurface = "default" | "featured";

function readTheme(surface: ChartSurface): ChartTheme {
  const style = getComputedStyle(document.documentElement);
  const token = (name: string) => style.getPropertyValue(name).trim();
  const fontFamily = getComputedStyle(document.body).fontFamily;
  if (surface === "featured") {
    // Lime and lavender lines on plum; a white pill tooltip with plum text.
    return {
      primary: token("--featured-lavender"),
      lime: token("--lime"),
      limeFill: token("--lime"),
      baseline: "rgba(255, 255, 255, 0.32)",
      actual: token("--featured-foreground"),
      threshold: token("--chart-4"),
      alert: token("--system-red"),
      // Lime at low opacity turns olive on plum: lavender glow, soft white band.
      glow: token("--featured-lavender"),
      band: "rgba(255, 255, 255, 0.1)",
      tooltip: "#ffffff",
      tooltipText: "#241d35",
      grid: "rgba(255, 255, 255, 0.1)",
      text: token("--featured-muted"),
      surface: token("--featured"),
      border: "rgba(255, 255, 255, 0.12)",
      foreground: token("--featured-foreground"),
      fontFamily,
    };
  }
  return {
    primary: token("--chart-1"),
    lime: token("--chart-lime"),
    limeFill: token("--lime"),
    baseline: token("--chart-2"),
    glow: token("--lavender"),
    band: withAlpha(token("--chart-lime"), 0.16),
    tooltip: token("--primary"),
    tooltipText: token("--primary-foreground"),
    actual: token("--chart-3"),
    threshold: token("--chart-4"),
    alert: token("--system-red"),
    grid: token("--chart-5"),
    text: token("--muted-foreground"),
    surface: token("--popover"),
    border: token("--border"),
    foreground: token("--foreground"),
    fontFamily,
  };
}

/**
 * The chart theme of the current light / dark mode. `null` until mounted (the canvas is
 * client-only): render a skeleton of the same height meanwhile.
 */
export function useChartTheme(surface: ChartSurface = "default"): ChartTheme | null {
  const { resolvedTheme } = useTheme();
  const [theme, setTheme] = useState<ChartTheme | null>(null);

  useEffect(() => {
    // Wait one frame so next-themes has applied the class on <html>.
    const frame = requestAnimationFrame(() => {
      const next = readTheme(surface);
      Chart.defaults.font.family = next.fontFamily;
      setTheme(next);
    });
    return () => cancelAnimationFrame(frame);
  }, [resolvedTheme, surface]);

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
  return `${label} : ${format(value)}`;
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
    animation: { duration: 250, easing: "easeOutQuad" },
    interaction: { mode: "index", intersect: false },
    // Smooth lines without dots; the hovered point is a ringed dot; thin rounded bars.
    elements: {
      line: { tension: 0.4, borderWidth: 2.5, borderCapStyle: "round", borderJoinStyle: "round" },
      point: {
        radius: 0,
        hoverRadius: 6,
        hoverBorderWidth: 3,
        hoverBackgroundColor: theme.surface,
        hitRadius: 8,
      },
      bar: { borderRadius: 999, borderSkipped: false },
    },
    layout: { padding: { top: 4 } },
    plugins: {
      hoverGlow: { color: theme.glow },
      legend: {
        position: "top",
        align: "start",
        labels: {
          color: theme.text,
          boxWidth: 8,
          boxHeight: 8,
          usePointStyle: true,
          pointStyle: "circle",
          padding: 16,
          font: { size: 12 },
        },
      },
      tooltip: {
        // A rounded pill: plum with white text (contrast 15:1).
        backgroundColor: theme.tooltip,
        borderWidth: 0,
        titleColor: theme.tooltipText,
        bodyColor: theme.tooltipText,
        titleFont: { size: 12, weight: 700 },
        bodyFont: { size: 12, weight: 500 },
        padding: { x: 14, y: 10 },
        cornerRadius: 16,
        caretSize: 6,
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
        border: { display: false },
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
          callback: (value) => formatNumber(Number(value)),
        },
        title: axisTitle(theme, titles.y),
      },
    },
  } as ChartOptions<T>;
}
