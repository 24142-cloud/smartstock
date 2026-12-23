import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

/**
 * Fixed-height box for a chart: the skeleton and the canvas take the same space, so
 * nothing moves when the chart appears. `summary` is read by screen readers.
 */
export function ChartFrame({
  ready,
  summary,
  height = 280,
  className,
  children,
}: {
  ready: boolean;
  summary: string;
  height?: number;
  className?: string;
  children?: React.ReactNode;
}) {
  return (
    <figure className={cn("relative w-full", className)} style={{ height }}>
      <figcaption className="sr-only">{summary}</figcaption>
      {ready ? children : <Skeleton className="size-full" />}
    </figure>
  );
}
