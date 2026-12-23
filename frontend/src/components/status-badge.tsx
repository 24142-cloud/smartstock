import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

/**
 * Status badges — one mapping everywhere (frontend/CLAUDE.md « Status badges »).
 * Subtle style: tinted background, darker text and a 1 px inset ring of the same hue.
 */

export type BadgeTone = "success" | "warning" | "danger" | "info" | "neutral";

export const TONE_CLASSES: Record<BadgeTone, string> = {
  success:
    "bg-emerald-50 text-emerald-700 ring-emerald-600/20 dark:bg-emerald-500/10 dark:text-emerald-400 dark:ring-emerald-500/20",
  warning:
    "bg-amber-50 text-amber-700 ring-amber-600/20 dark:bg-amber-500/10 dark:text-amber-400 dark:ring-amber-500/20",
  danger:
    "bg-red-50 text-red-700 ring-red-600/20 dark:bg-red-500/10 dark:text-red-400 dark:ring-red-500/20",
  info: "bg-sky-50 text-sky-700 ring-sky-600/20 dark:bg-sky-500/10 dark:text-sky-400 dark:ring-sky-500/20",
  neutral:
    "bg-zinc-50 text-zinc-700 ring-zinc-600/20 dark:bg-zinc-500/10 dark:text-zinc-400 dark:ring-zinc-500/20",
};

type StatusEntry = { label: string; tone: BadgeTone };

/** Product stock status (`stock_status` filter of products/). */
export type StockStatus = "ok" | "low" | "out";
export const STOCK_STATUS: Record<StockStatus, StatusEntry> = {
  ok: { label: "En stock", tone: "success" },
  low: { label: "Stock faible", tone: "warning" },
  out: { label: "Rupture", tone: "danger" },
};

/** Anomaly risk level. */
export type RiskLevel = "HIGH" | "MEDIUM" | "LOW";
export const RISK_LEVEL: Record<RiskLevel, StatusEntry> = {
  HIGH: { label: "Risque élevé", tone: "danger" },
  MEDIUM: { label: "Risque moyen", tone: "warning" },
  LOW: { label: "Risque faible", tone: "neutral" },
};

/** Recommendation priority. */
export type Priority = "HIGH" | "MEDIUM" | "LOW";
export const PRIORITY: Record<Priority, StatusEntry> = {
  HIGH: { label: "Priorité haute", tone: "danger" },
  MEDIUM: { label: "Priorité moyenne", tone: "warning" },
  LOW: { label: "Priorité basse", tone: "neutral" },
};

/** Purchase order status (derived from its lines). */
export type OrderStatus = "PENDING" | "PARTIALLY_RECEIVED" | "RECEIVED" | "CANCELLED";
export const ORDER_STATUS: Record<OrderStatus, StatusEntry> = {
  PENDING: { label: "En attente", tone: "info" },
  PARTIALLY_RECEIVED: { label: "Partiellement reçue", tone: "warning" },
  RECEIVED: { label: "Reçue", tone: "success" },
  CANCELLED: { label: "Annulée", tone: "neutral" },
};

/** Stock status of a quantity against its minimum threshold (same rule as the API). */
export function stockStatusOf(quantity: number, minThreshold: number): StockStatus {
  if (quantity <= 0) return "out";
  if (quantity <= minThreshold) return "low";
  return "ok";
}

export function StatusBadge({
  tone,
  className,
  children,
}: {
  tone: BadgeTone;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <Badge data-tone={tone} className={cn("ring-1 ring-inset", TONE_CLASSES[tone], className)}>
      {children}
    </Badge>
  );
}

function MappedBadge({ entry, className }: { entry: StatusEntry; className?: string }) {
  return (
    <StatusBadge tone={entry.tone} className={className}>
      {entry.label}
    </StatusBadge>
  );
}

export function StockStatusBadge({
  status,
  className,
}: {
  status: StockStatus;
  className?: string;
}) {
  return <MappedBadge entry={STOCK_STATUS[status]} className={className} />;
}

export function RiskBadge({ level, className }: { level: RiskLevel; className?: string }) {
  return <MappedBadge entry={RISK_LEVEL[level]} className={className} />;
}

export function PriorityBadge({ priority, className }: { priority: Priority; className?: string }) {
  return <MappedBadge entry={PRIORITY[priority]} className={className} />;
}

export function OrderStatusBadge({
  status,
  className,
}: {
  status: OrderStatus;
  className?: string;
}) {
  return <MappedBadge entry={ORDER_STATUS[status]} className={className} />;
}

/** ABC/XYZ class: neutral badge with mono text, e.g. « AX ». */
export function ClassBadge({ value, className }: { value: string; className?: string }) {
  return (
    <StatusBadge tone="neutral" className={cn("font-mono tracking-wide", className)}>
      {value}
    </StatusBadge>
  );
}
