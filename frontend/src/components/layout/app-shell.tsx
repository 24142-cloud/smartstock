"use client";

import { Menu, Search } from "lucide-react";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import { SmartStockWordmark } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";

import { CommandPalette, type PaletteAction, type PaletteProduct } from "./command-palette";
import { NotificationsBell, type Notification } from "./notifications-bell";
import { AppSidebar, SidebarNav, type ShellUser } from "./sidebar";
import { ThemeToggle } from "./theme-toggle";
import { UserMenu } from "./user-menu";

const COLLAPSED_KEY = "smartstock.sidebar-collapsed";

/**
 * Sidebar (collapsible; a sheet on mobile) + top bar (⌘K search, notifications, theme,
 * user menu) + the page content, max 1400 px wide.
 */
export function AppShell({
  user,
  alertCount,
  notifications,
  products,
  actions,
  onLogout,
  activeHref,
  children,
}: {
  user: ShellUser;
  alertCount: number;
  notifications: Notification[];
  products: PaletteProduct[];
  actions: PaletteAction[];
  onLogout: () => void;
  /** Overrides the route used to highlight the navigation (examples on /design). */
  activeHref?: string;
  children: React.ReactNode;
}) {
  const routePath = usePathname();
  const pathname = activeHref ?? routePath;
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);

  useEffect(() => {
    // Client-only preference (avoids a hydration mismatch).
    const frame = requestAnimationFrame(() => {
      setCollapsed(localStorage.getItem(COLLAPSED_KEY) === "true");
    });
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((open) => !open);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  const changeCollapsed = (value: boolean) => {
    setCollapsed(value);
    localStorage.setItem(COLLAPSED_KEY, String(value));
  };

  return (
    <div className="flex min-h-dvh w-full">
      <a
        href="#contenu"
        className="sr-only z-50 rounded-md bg-primary px-3 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        Aller au contenu
      </a>
      <AppSidebar
        user={user}
        pathname={pathname}
        alertCount={alertCount}
        collapsed={collapsed}
        onCollapsedChange={changeCollapsed}
      />
      <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
        <SheetContent side="left" className="w-sidebar gap-0 p-0">
          <SheetTitle className="flex h-topbar items-center px-4">
            <SmartStockWordmark />
          </SheetTitle>
          <SheetDescription className="sr-only">Navigation principale</SheetDescription>
          <div className="min-h-0 flex-1 overflow-y-auto">
            <SidebarNav
              role={user.role}
              pathname={pathname}
              alertCount={alertCount}
              onNavigate={() => setMobileOpen(false)}
            />
          </div>
        </SheetContent>
      </Sheet>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-topbar shrink-0 items-center gap-2 border-b border-border bg-background/95 px-4 backdrop-blur-sm md:px-6">
          <Button
            variant="ghost"
            size="icon"
            className="lg:hidden"
            onClick={() => setMobileOpen(true)}
            aria-label="Ouvrir la navigation"
          >
            <Menu strokeWidth={1.75} />
          </Button>
          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            className="flex h-9 w-full max-w-80 min-w-0 items-center gap-2 rounded-md border border-input bg-card px-3 text-sm text-muted-foreground transition-colors duration-150 ease-out outline-none hover:border-muted-foreground/40 focus-visible:ring-3 focus-visible:ring-ring/50"
            aria-keyshortcuts="Control+K Meta+K"
          >
            <Search className="size-4 shrink-0" strokeWidth={1.75} aria-hidden />
            <span className="truncate">Rechercher…</span>
            <kbd className="ml-auto hidden rounded-sm border border-border bg-muted px-1.5 font-mono text-[0.6875rem] text-foreground/70 sm:inline">
              ⌘K
            </kbd>
          </button>
          <div className="ml-auto flex items-center gap-1">
            <NotificationsBell notifications={notifications} />
            <ThemeToggle />
            <UserMenu user={user} onLogout={onLogout} />
          </div>
        </header>
        <main id="contenu" className="mx-auto w-full max-w-content flex-1 px-4 py-6 md:px-6">
          {children}
        </main>
      </div>

      <CommandPalette
        open={paletteOpen}
        onOpenChange={setPaletteOpen}
        role={user.role}
        products={products}
        actions={actions}
      />
    </div>
  );
}
