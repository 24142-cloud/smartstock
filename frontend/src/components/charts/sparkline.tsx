import { cn } from "@/lib/utils";

const WIDTH = 96;
const HEIGHT = 28;
const PAD = 2;

/**
 * A small trend line (lavender, soft area below) for a row of a list. Decorative: the row
 * states the number it summarises, so the line is hidden from screen readers.
 */
export function Sparkline({ values, className }: { values: number[]; className?: string }) {
  const series = values.length > 1 ? values : [values[0] ?? 0, values[0] ?? 0];
  const max = Math.max(...series, 1);
  const step = (WIDTH - PAD * 2) / (series.length - 1);
  const points = series.map(
    (value, index) =>
      [PAD + index * step, HEIGHT - PAD - (value / max) * (HEIGHT - PAD * 2)] as const,
  );
  const line = points.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const [lastX, lastY] = points[points.length - 1]!;
  return (
    <svg
      viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
      width={WIDTH}
      height={HEIGHT}
      aria-hidden
      className={cn("shrink-0 overflow-visible text-lavender", className)}
    >
      <polygon
        points={`${PAD},${HEIGHT - PAD} ${line} ${lastX.toFixed(1)},${HEIGHT - PAD}`}
        fill="currentColor"
        opacity={0.16}
      />
      <polyline
        points={line}
        fill="none"
        stroke="currentColor"
        strokeWidth={1.5}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx={lastX} cy={lastY} r={2.25} fill="currentColor" />
    </svg>
  );
}
