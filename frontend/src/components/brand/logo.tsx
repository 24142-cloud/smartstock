import { cn } from "@/lib/utils";

/** Geometry of the mark, shared with src/app/icon.svg (viewBox 0 0 32 32). */
export const MARK_TILE_RADIUS = 10;
export const MARK_BARS = [
  { x: 11, y: 8, width: 10 },
  { x: 9, y: 14, width: 14 },
  { x: 7, y: 20, width: 18 },
] as const;

type MarkProps = React.SVGProps<SVGSVGElement> & {
  /** Accessible name; leave empty when the mark sits next to the wordmark. */
  title?: string;
};

/**
 * The SmartStock mark: three stacked lime bars, widest at the bottom (stock on a shelf),
 * on a deep plum rounded tile — readable on the lavender and the dark backgrounds.
 */
export function SmartStockMark({ title, className, ...props }: MarkProps) {
  return (
    <svg
      viewBox="0 0 32 32"
      className={cn("size-8 shrink-0", className)}
      role={title ? "img" : undefined}
      aria-hidden={title ? undefined : true}
      {...props}
    >
      {title ? <title>{title}</title> : null}
      <rect width={32} height={32} rx={MARK_TILE_RADIUS} className="fill-brand-tile" />
      {MARK_BARS.map((bar) => (
        <rect
          key={bar.y}
          x={bar.x}
          y={bar.y}
          width={bar.width}
          height={4}
          rx={2}
          className="fill-lime"
        />
      ))}
    </svg>
  );
}

/** Mark + « SmartStock » in Plus Jakarta Sans bold. `collapsed` keeps only the mark. */
export function SmartStockWordmark({
  className,
  collapsed = false,
}: {
  className?: string;
  collapsed?: boolean;
}) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <SmartStockMark title={collapsed ? "SmartStock" : undefined} />
      {collapsed ? null : (
        <span className="text-base font-bold tracking-tight text-foreground">SmartStock</span>
      )}
    </span>
  );
}
