"use client";

import Link from "next/link";
import { PanelLeftClose, PanelLeftOpen } from "lucide-react";

import { SmartStockWordmark } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { formatQuantity } from "@/lib/format";
import { cn } from "@/lib/utils";

import { isActive, navGroupsFor, ROLE_LABELS, type Role } from "./nav";

export type ShellUser = { fullName: string; email: string; role: Role };

export function initials(fullName: string): string {
  return fullName
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");
}

/** The navigation list, shared by the desktop sidebar and the mobile sheet. */
export function SidebarNav({
  role,
  pathname,
  alertCount,
  collapsed = false,
  includeUnbuilt = false,
  onNavigate,
}: {
  role: Role;
  pathname: string;
  alertCount: number;
  collapsed?: boolean;
  /** Lists the pages of later phases too (the /design preview only). */
  includeUnbuilt?: boolean;
  onNavigate?: () => void;
}) {
  return (
    <nav aria-label="Navigation principale" className="flex flex-col gap-5 py-2 pr-2 pl-3">
      {navGroupsFor(role, { includeUnbuilt }).map((group) => (
        <div key={group.title} className="flex flex-col gap-0.5">
          {collapsed ? (
            <div className="mx-2 mb-1 h-px bg-border first:hidden" aria-hidden />
          ) : (
            <p className="px-3 pb-1 text-xs font-semibold text-muted-foreground">{group.title}</p>
          )}
          <ul className="flex flex-col gap-0.5">
            {group.items.map((item) => {
              const active = isActive(item.href, pathname);
              const count = item.showAlertCount ? alertCount : 0;
              const link = (
                <Link
                  href={item.href}
                  onClick={onNavigate}
                  aria-current={active ? "page" : undefined}
                  aria-label={
                    collapsed
                      ? count > 0
                        ? `${item.title} (${count} ouvertes)`
                        : item.title
                      : undefined
                  }
                  className={cn(
                    "group/nav relative flex h-10 items-center gap-2 rounded-full pr-1.5 pl-1 text-sm transition-colors duration-200 ease-out outline-none focus-visible:ring-2 focus-visible:ring-sidebar-ring",
                    // Active: a white pill row with a plum icon chip; others: pale lavender chips.
                    active
                      ? "bg-card font-semibold text-foreground shadow-card dark:bg-raised"
                      : "font-medium text-foreground hover:bg-card/60",
                    collapsed && "w-10 justify-center px-0",
                  )}
                >
                  <span
                    className={cn(
                      "flex size-8 shrink-0 items-center justify-center rounded-full transition-colors duration-200",
                      active
                        ? "bg-primary text-primary-foreground"
                        : "bg-muted text-foreground group-hover/nav:bg-card",
                    )}
                    aria-hidden
                  >
                    <item.icon className="size-4" strokeWidth={1.75} />
                  </span>
                  {collapsed ? (
                    count > 0 ? (
                      <span
                        className="absolute top-0.5 right-0.5 size-2 rounded-full bg-system-red ring-2 ring-background"
                        aria-hidden
                      />
                    ) : null
                  ) : (
                    <>
                      <span className="truncate">{item.title}</span>
                      {count > 0 ? (
                        <span
                          className={cn(
                            // Solid: a tinted pill would not reach 4.5:1 on the lavender.
                            "ml-auto rounded-full bg-destructive-solid px-1.5 text-xs font-semibold text-white tabular-nums",
                          )}
                          aria-label={`${count} alertes ouvertes`}
                        >
                          {formatQuantity(count)}
                        </span>
                      ) : null}
                    </>
                  )}
                </Link>
              );
              return (
                <li key={item.href}>
                  {collapsed ? (
                    <Tooltip>
                      <TooltipTrigger asChild>{link}</TooltipTrigger>
                      <TooltipContent side="right">{item.title}</TooltipContent>
                    </Tooltip>
                  ) : (
                    link
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

/**
 * Desktop sidebar: expanded with labels (about 17 pages need them), each item with a round
 * icon chip; collapses to a 64 px icon rail with tooltips. User card at the bottom.
 */
export function AppSidebar({
  user,
  pathname,
  alertCount,
  collapsed,
  includeUnbuilt = false,
  onCollapsedChange,
}: {
  user: ShellUser;
  pathname: string;
  alertCount: number;
  collapsed: boolean;
  includeUnbuilt?: boolean;
  onCollapsedChange: (collapsed: boolean) => void;
}) {
  return (
    <aside
      className={cn(
        // The page lavender itself: no separate panel, only a hairline on the right.
        "sticky top-0 hidden h-dvh shrink-0 flex-col border-r border-sidebar-border bg-background transition-[width] duration-200 ease-out lg:flex",
        collapsed ? "w-sidebar-collapsed" : "w-sidebar",
      )}
    >
      <div className={cn("flex h-topbar items-center px-4", collapsed && "justify-center px-0")}>
        <Link
          href="/"
          className="rounded-md outline-none focus-visible:ring-2 focus-visible:ring-ring"
          aria-label="SmartStock — Accueil"
        >
          <SmartStockWordmark collapsed={collapsed} />
        </Link>
      </div>
      <div className="min-h-0 flex-1 [scrollbar-width:thin] overflow-y-auto">
        <SidebarNav
          role={user.role}
          pathname={pathname}
          alertCount={alertCount}
          collapsed={collapsed}
          includeUnbuilt={includeUnbuilt}
        />
      </div>
      <div
        className={cn(
          "m-3 flex items-center gap-2 rounded-full bg-card p-1.5 shadow-card",
          collapsed && "mx-2 flex-col rounded-3xl px-0",
        )}
      >
        <span
          className="flex size-8 shrink-0 items-center justify-center rounded-full bg-lime text-xs font-bold text-lime-foreground"
          aria-hidden
        >
          {initials(user.fullName)}
        </span>
        {collapsed ? null : (
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium">{user.fullName}</p>
            <p className="truncate text-xs text-muted-foreground">{ROLE_LABELS[user.role]}</p>
          </div>
        )}
        <Button
          variant="ghost"
          size="icon-sm"
          className="shrink-0"
          onClick={() => onCollapsedChange(!collapsed)}
          aria-label={collapsed ? "Déplier la barre latérale" : "Replier la barre latérale"}
          aria-expanded={!collapsed}
        >
          {collapsed ? <PanelLeftOpen strokeWidth={1.5} /> : <PanelLeftClose strokeWidth={1.5} />}
        </Button>
      </div>
    </aside>
  );
}
