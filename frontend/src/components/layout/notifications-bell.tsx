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

/**
 * Header bell: open alerts + new high-risk anomalies (notifications/summary/). `count` is
 * the total to handle; the list shows the most recent ones only.
 */
export function NotificationsBell({
  notifications,
  count = notifications.length,
}: {
  notifications: Notification[];
  count?: number;
}) {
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
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <p className="text-sm font-semibold">Notifications</p>
          <span className="text-xs text-muted-foreground tabular-nums">
            {count > 1 ? `${count} non traitées` : `${count} non traitée`}
          </span>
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
        <div className="border-t border-border p-2">
          <Button variant="ghost" className="w-full" asChild>
            <Link href="/alertes" onClick={() => setOpen(false)}>
              Voir toutes les alertes
            </Link>
          </Button>
        </div>
      </PopoverContent>
    </Popover>
  );
}
