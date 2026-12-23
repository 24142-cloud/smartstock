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
 * One KPI: the value is the hero (32 px bold), with a 14 px muted label above and one
 * secondary line below that wraps rather than being cut. Lay tiles out at most three per
 * row at 1280 px, so a value like « 1,3 M MRU » has room. `tone` colors the value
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
      <p className="text-sm font-medium text-muted-foreground">{label}</p>
      {loading ? (
        <>
          <Skeleton className="mt-2 h-10 w-28 max-w-full" />
          <Skeleton className="mt-1.5 h-4 w-32 max-w-full" />
        </>
      ) : (
        <>
          <p
            data-numeric
            className={cn("mt-2 h-10 text-kpi font-bold whitespace-nowrap", VALUE_TONE[tone])}
          >
            {value}
          </p>
          {/* Wraps instead of truncating: KPI text is never cut. */}
          <p className="mt-1.5 min-h-4 text-xs leading-4 text-pretty text-muted-foreground">
            {hint}
          </p>
        </>
      )}
    </>
  );
  const frame = "block rounded-xl bg-card p-6 shadow-card";

  if (href && !loading) {
    return (
      <Link
        href={href}
        className={cn(
          frame,
          "transition-shadow duration-200 ease-out outline-none hover:shadow-raised focus-visible:ring-3 focus-visible:ring-ring/50",
        )}
      >
        {body}
      </Link>
    );
  }
  return <div className={frame}>{body}</div>;
}
