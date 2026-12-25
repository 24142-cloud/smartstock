"use client";

import { Bell } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { formatRelative } from "@/lib/format";
import { cn } from "@/lib/utils";

export type Notification = {
  id: string;
  title: string;
  description: string;
  occurredAt: string;
  href: string;
  tone: "danger" | "warning";
};

/** « 12 alertes ouvertes · 2 anomalies à risque élevé » (only the parts that are not 0). */
function breakdown(alerts: number, anomalies: number): string {
  const parts: string[] = [];
  if (alerts > 0) parts.push(`${alerts} ${alerts > 1 ? "alertes ouvertes" : "alerte ouverte"}`);
  if (anomalies > 0) {
    parts.push(`${anomalies} ${anomalies > 1 ? "anomalies" : "anomalie"} à risque élevé`);
  }
  return parts.join(" · ");
}

/**
 * Header bell: open alerts + new high-risk anomalies (notifications/summary/). The badge is
 * their sum, so it is never below the sidebar « Alertes » count (the same `alertCount`),
 * and the list header says what it is made of. The list shows the most recent items only.
 */
export function NotificationsBell({
  notifications,
  alertCount,
  anomalyCount = 0,
}: {
  notifications: Notification[];
  /** Open alerts: the number next to « Alertes » in the sidebar. */
  alertCount: number;
  /** New (not reviewed) high-risk anomalies. */
  anomalyCount?: number;
}) {
  const count = alertCount + anomalyCount;
  const [open, setOpen] = useState(false);
  // Reference time for « il y a 2 h », taken when the list opens.
  const [now, setNow] = useState(() => new Date(0));
  const changeOpen = (next: boolean) => {
    if (next) setNow(new Date());
    setOpen(next);
  };

  return (
    <Popover open={open} onOpenChange={changeOpen}>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="icon" className="relative">
          <Bell strokeWidth={1.5} aria-hidden />
          <span className="sr-only">
            {count > 0
              ? `Notifications, ${count} ${count > 1 ? "non traitées" : "non traitée"}`
              : "Notifications"}
          </span>
          {count > 0 ? (
            <span
              className="absolute top-1 right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-destructive-solid px-1 text-[0.625rem] font-semibold text-white tabular-nums"
              aria-hidden
            >
              {count > 99 ? "99+" : count}
            </span>
          ) : null}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-[min(22rem,calc(100vw-2rem))] gap-0 p-0">
        <div className="border-b border-border px-4 py-3">
          <div className="flex items-center justify-between gap-3">
            <p className="text-sm font-semibold">Notifications</p>
            <span className="text-xs text-muted-foreground tabular-nums">
              {count > 1 ? `${count} non traitées` : `${count} non traitée`}
            </span>
          </div>
          {count > 0 ? (
            <p className="mt-0.5 text-xs text-muted-foreground tabular-nums">
              {breakdown(alertCount, anomalyCount)}
            </p>
          ) : null}
        </div>
        {count === 0 ? (
          <p className="px-4 py-8 text-center text-sm text-muted-foreground">
            Aucune alerte ouverte ni anomalie à risque élevé.
          </p>
        ) : (
          <ul className="max-h-80 divide-y divide-border overflow-y-auto">
            {notifications.map((item) => (
              <li key={item.id}>
                <Link
                  href={item.href}
                  onClick={() => setOpen(false)}
                  className="flex gap-3 px-4 py-3 transition-colors duration-200 outline-none hover:bg-accent focus-visible:bg-accent"
                >
                  <span
                    className={cn(
                      "mt-1.5 size-2 shrink-0 rounded-full",
                      item.tone === "danger" ? "bg-destructive" : "bg-warning",
                    )}
                    aria-hidden
                  />
                  <span className="min-w-0 space-y-0.5">
                    <span className="block truncate text-sm font-medium">{item.title}</span>
                    <span className="block text-xs text-muted-foreground">{item.description}</span>
                    <span className="block text-xs text-muted-foreground">
                      {formatRelative(item.occurredAt, now)}
                    </span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
        <div className="flex gap-1 border-t border-border p-2">
          <Button variant="ghost" className="flex-1" asChild>
            <Link href="/alertes" onClick={() => setOpen(false)}>
              Voir les alertes
            </Link>
          </Button>
          <Button variant="ghost" className="flex-1" asChild>
            <Link href="/anomalies" onClick={() => setOpen(false)}>
              Voir les anomalies
            </Link>
          </Button>
        </div>
      </PopoverContent>
    </Popover>
  );
}
