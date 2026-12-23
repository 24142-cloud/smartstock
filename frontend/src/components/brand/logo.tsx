import { cn } from "@/lib/utils";

/** Bar geometry of the mark, shared with src/app/icon.svg (viewBox 0 0 24 24). */
export const MARK_BARS = [
  { x: 7, y: 4.5, width: 10 },
  { x: 5, y: 10, width: 14 },
  { x: 3, y: 15.5, width: 18 },
] as const;

type MarkProps = React.SVGProps<SVGSVGElement> & {
  /** Accessible name; leave empty when the mark sits next to the wordmark. */
  title?: string;
};

/** The SmartStock mark: three stacked rounded bars, widest at the bottom, in the accent color. */
export function SmartStockMark({ title, className, ...props }: MarkProps) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="currentColor"
      className={cn("size-6 shrink-0 text-primary", className)}
      role={title ? "img" : undefined}
      aria-hidden={title ? undefined : true}
      {...props}
    >
      {title ? <title>{title}</title> : null}
      {MARK_BARS.map((bar) => (
        <rect key={bar.y} x={bar.x} y={bar.y} width={bar.width} height={4} rx={2} />
      ))}
    </svg>
  );
}

/** Mark + « SmartStock » in Geist semibold. `collapsed` keeps only the mark. */
export function SmartStockWordmark({
  className,
  collapsed = false,
}: {
  className?: string;
  collapsed?: boolean;
}) {
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <SmartStockMark title={collapsed ? "SmartStock" : undefined} />
      {collapsed ? null : (
        <span className="text-[0.9375rem] font-semibold tracking-tight text-foreground">
          SmartStock
        </span>
      )}
    </span>
  );
}
