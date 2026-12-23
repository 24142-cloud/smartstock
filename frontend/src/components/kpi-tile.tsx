import Link from "next/link";

import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";

type KpiTone = "default" | "danger" | "warning";

const VALUE_TONE: Record<KpiTone, string> = {
  default: "text-foreground",
  danger: "text-destructive",
  warning: "text-warning",
};

/**
 * One KPI: label 12 px muted, value 24 px, one secondary line. `tone` colors the value
 * (« En rupture » red and « Stock faible » amber when above zero). With `href`, the whole
 * tile opens the matching filtered list.
 */
export function KpiTile({
  label,
  value,
  hint,
  tone = "default",
  href,
  loading = false,
}: {
  label: string;
  value: string;
  hint?: string;
  tone?: KpiTone;
  href?: string;
  loading?: boolean;
}) {
  const body = (
    <>
      <p className="text-xs text-muted-foreground">{label}</p>
      {loading ? (
        <>
          <Skeleton className="mt-2 h-8 w-24 max-w-full" />
          <Skeleton className="mt-1 h-4 w-32 max-w-full" />
        </>
      ) : (
        <>
          <p
            data-numeric
            className={cn("mt-2 h-8 text-2xl font-semibold tracking-tight", VALUE_TONE[tone])}
          >
            {value}
          </p>
          <p className="mt-1 h-4 truncate text-xs text-muted-foreground">{hint}</p>
        </>
      )}
    </>
  );
  const frame = "block rounded-xl border border-border bg-card p-5";

  if (href && !loading) {
    return (
      <Link
        href={href}
        className={cn(
          frame,
          "transition-colors duration-150 ease-out outline-none hover:border-muted-foreground/40 focus-visible:ring-3 focus-visible:ring-ring/50",
        )}
      >
        {body}
      </Link>
    );
  }
  return <div className={frame}>{body}</div>;
}
