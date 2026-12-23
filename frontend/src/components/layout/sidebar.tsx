"use client";

import Link from "next/link";
import { PanelLeftClose, PanelLeftOpen } from "lucide-react";

import { SmartStockWordmark } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { TONE_CLASSES } from "@/components/status-badge";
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
  onNavigate,
}: {
  role: Role;
  pathname: string;
  alertCount: number;
  collapsed?: boolean;
  onNavigate?: () => void;
}) {
  return (
    <nav aria-label="Navigation principale" className="flex flex-col gap-5 px-2 py-3">
      {navGroupsFor(role).map((group) => (
        <div key={group.title} className="flex flex-col gap-0.5">
          {collapsed ? (
            <div className="mx-2 mb-1 h-px bg-border first:hidden" aria-hidden />
          ) : (
            <p className="px-2.5 pb-1 text-xs font-medium text-muted-foreground">{group.title}</p>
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
                    "relative flex h-9 items-center gap-2.5 rounded-md px-2.5 text-sm transition-colors duration-150 ease-out outline-none focus-visible:ring-2 focus-visible:ring-sidebar-ring",
                    active
                      ? "bg-sidebar-accent font-medium text-sidebar-accent-foreground"
                      : "text-muted-foreground hover:bg-muted hover:text-foreground",
                    collapsed && "justify-center px-0",
                  )}
                >
                  <item.icon className="size-[18px] shrink-0" strokeWidth={1.75} aria-hidden />
                  {collapsed ? (
                    count > 0 ? (
                      <span
                        className="absolute top-1.5 right-2 size-1.5 rounded-full bg-destructive"
                        aria-hidden
                      />
                    ) : null
                  ) : (
                    <>
                      <span className="truncate">{item.title}</span>
                      {count > 0 ? (
                        <span
                          className={cn(
                            "ml-auto rounded-md px-1.5 text-xs font-medium tabular-nums ring-1 ring-inset",
                            TONE_CLASSES.danger,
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

/** Desktop sidebar: 240 px, 56 px when collapsed; user name and role at the bottom. */
export function AppSidebar({
  user,
  pathname,
  alertCount,
  collapsed,
  onCollapsedChange,
}: {
  user: ShellUser;
  pathname: string;
  alertCount: number;
  collapsed: boolean;
  onCollapsedChange: (collapsed: boolean) => void;
}) {
  return (
    <aside
      className={cn(
        "sticky top-0 hidden h-dvh shrink-0 flex-col border-r border-sidebar-border bg-sidebar transition-[width] duration-200 ease-out lg:flex",
        collapsed ? "w-sidebar-collapsed" : "w-sidebar",
      )}
    >
      <div className={cn("flex h-topbar items-center px-4", collapsed && "justify-center px-0")}>
        <Link
          href="/tableau-de-bord"
          className="rounded-md outline-none focus-visible:ring-2 focus-visible:ring-ring"
          aria-label="SmartStock — Tableau de bord"
        >
          <SmartStockWordmark collapsed={collapsed} />
        </Link>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto">
        <SidebarNav
          role={user.role}
          pathname={pathname}
          alertCount={alertCount}
          collapsed={collapsed}
        />
      </div>
      <div
        className={cn(
          "flex items-center gap-2 border-t border-sidebar-border p-3",
          collapsed && "flex-col px-0",
        )}
      >
        <span
          className="flex size-8 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-medium"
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
          onClick={() => onCollapsedChange(!collapsed)}
          aria-label={collapsed ? "Déplier la barre latérale" : "Replier la barre latérale"}
          aria-expanded={!collapsed}
        >
          {collapsed ? <PanelLeftOpen strokeWidth={1.75} /> : <PanelLeftClose strokeWidth={1.75} />}
        </Button>
      </div>
    </aside>
  );
}
