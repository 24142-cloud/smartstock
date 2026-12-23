import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

/**
 * Status badges — one mapping everywhere (frontend/CLAUDE.md « Status badges »).
 * Soft tinted pills: the status color at 14 % behind darker text (WCAG AA). Status colors
 * are green / amber / coral / lavender-blue / gray; the lime accent is never a status.
 */

export type BadgeTone = "success" | "warning" | "danger" | "info" | "neutral";

export const TONE_CLASSES: Record<BadgeTone, string> = {
  success: "bg-system-green/14 text-success dark:bg-system-green/18",
  warning: "bg-system-orange/14 text-warning dark:bg-system-orange/18",
  danger: "bg-system-red/14 text-destructive dark:bg-system-red/18",
  info: "bg-system-blue/14 text-info dark:bg-system-blue/18",
  neutral: "bg-system-gray/14 text-muted-foreground dark:bg-system-gray/18",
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

/** User account status (`is_active`). */
export const ACCOUNT_STATUS: Record<"active" | "inactive", StatusEntry> = {
  active: { label: "Actif", tone: "success" },
  inactive: { label: "Désactivé", tone: "neutral" },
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
    <Badge data-tone={tone} className={cn(TONE_CLASSES[tone], className)}>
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

export function AccountStatusBadge({ active, className }: { active: boolean; className?: string }) {
  return (
    <MappedBadge entry={ACCOUNT_STATUS[active ? "active" : "inactive"]} className={className} />
  );
}

/** ABC/XYZ class: neutral badge with mono text, e.g. « AX ». */
export function ClassBadge({ value, className }: { value: string; className?: string }) {
  return (
    <StatusBadge tone="neutral" className={cn("font-mono tracking-wide", className)}>
      {value}
    </StatusBadge>
  );
}

/**
 * A soft pale-lavender pill for a value in a table or a list (« 12 j », « 9,4 jours »),
 * like a duration chip. Not a status: it carries no color meaning.
 */
export function ValuePill({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <span
      data-numeric
      className={cn(
        "inline-flex h-6 items-center rounded-full bg-muted px-2.5 text-xs font-semibold whitespace-nowrap text-foreground tabular-nums",
        className,
      )}
    >
      {children}
    </span>
  );
}

/**
 * A badge placed straight on the lavender page (a page header): its tint is laid on a
 * white pill, as inside a card — a tint over lavender does not reach 4.5:1.
 */
export function OnPage({ children }: { children: React.ReactNode }) {
  return <span className="inline-flex rounded-full bg-card">{children}</span>;
}
