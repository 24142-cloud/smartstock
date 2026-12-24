"use client";

import { useQuery } from "@tanstack/react-query";
import {
  ArrowDownToLine,
  ArrowUpFromLine,
  ClipboardList,
  Plus,
  SlidersHorizontal,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { AppShell } from "@/components/layout/app-shell";
import type { PaletteAction, PaletteProduct } from "@/components/layout/command-palette";
import type { Notification } from "@/components/layout/notifications-bell";
import { Button } from "@/components/ui/button";
import { useNotificationSummary } from "@/features/alerts/api";
import { catalogKeys, loadProducts } from "@/features/catalog/api";
import { MovementSheetProvider, useMovementSheet } from "@/features/movements/movement-sheet";
import { NOTICE_COOKIE } from "@/lib/auth/constants";
import { SessionProvider, useLogout, type SessionUser } from "@/lib/auth/session";
import { formatQuantity } from "@/lib/format";

const NOTICES: Record<string, string> = {
  "admin-only": "Cette page est réservée aux administrateurs.",
};

/** Reads and deletes the one-shot notice left by `proxy.ts`, then shows it as a toast. */
function useProxyNotice() {
  useEffect(() => {
    const match = document.cookie.match(new RegExp(`(?:^|; )${NOTICE_COOKIE}=([^;]*)`));
    if (!match) return;
    document.cookie = `${NOTICE_COOKIE}=; Max-Age=0; Path=/; SameSite=Lax`;
    const message = NOTICES[decodeURIComponent(match[1] ?? "")];
    if (message) toast.error(message, { id: NOTICE_COOKIE });
  }, []);
}

/** Products matching the text typed in ⌘K (2 characters at least, debounced 200 ms). */
function usePaletteProducts(): [PaletteProduct[], (search: string) => void] {
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setSearch(typed.trim()), 200);
    return () => clearTimeout(timer);
  }, [typed]);
  const filters = { search, page: 1, page_size: 8 };
  const query = useQuery({
    queryKey: catalogKeys.productList(filters),
    queryFn: ({ signal }) => loadProducts(filters, signal),
    enabled: search.length >= 2,
    staleTime: 30_000,
  });
  const products =
    search.length >= 2
      ? (query.data?.results ?? []).map((product) => ({
          id: String(product.id),
          name: product.name,
          reference: product.reference,
          meta: `${formatQuantity(product.quantity)} en stock`,
        }))
      : [];
  return [products, setTyped];
}

/** The bell's items and counts, polled every 60 s (`undefined` until the first answer). */
function useNotifications() {
  const summary = useNotificationSummary();
  if (!summary.data) return { items: undefined, total: 0, openAlerts: 0 };
  const items: Notification[] = summary.data.items.map((item) => ({
    id: `${item.kind}-${item.id}`,
    title: item.title,
    description: item.message,
    occurredAt: item.created_at,
    href: item.link,
    tone: item.severity,
  }));
  return {
    items,
    total: summary.data.open_alerts_count + summary.data.new_high_risk_anomalies_count,
    openAlerts: summary.data.open_alerts_count,
  };
}

function Shell({ user, children }: { user: SessionUser; children: React.ReactNode }) {
  useProxyNotice();
  const logout = useLogout();
  const router = useRouter();
  const openMovement = useMovementSheet();
  const notifications = useNotifications();
  const [products, onProductSearch] = usePaletteProducts();
  const actions: PaletteAction[] = [
    {
      id: "record-in",
      label: "Enregistrer une entrée",
      icon: ArrowDownToLine,
      onSelect: () => openMovement({ type: "IN" }),
    },
    {
      id: "record-out",
      label: "Enregistrer une sortie",
      icon: ArrowUpFromLine,
      onSelect: () => openMovement({ type: "OUT" }),
    },
    {
      id: "record-adjustment",
      label: "Enregistrer un ajustement",
      icon: SlidersHorizontal,
      onSelect: () => openMovement({ type: "ADJUSTMENT" }),
    },
    {
      id: "new-order",
      label: "Nouvelle commande fournisseur",
      icon: ClipboardList,
      onSelect: () => router.push("/commandes/nouveau"),
    },
    ...(user.role === "ADMIN"
      ? [
          {
            id: "new-product",
            label: "Nouveau produit",
            icon: Plus,
            onSelect: () => router.push("/produits/nouveau"),
          },
          {
            id: "new-supplier",
            label: "Nouveau fournisseur",
            icon: Plus,
            onSelect: () => router.push("/fournisseurs/nouveau"),
          },
        ]
      : []),
  ];
  return (
    <AppShell
      user={{ fullName: user.full_name || user.email, email: user.email, role: user.role }}
      alertCount={notifications.openAlerts}
      notifications={notifications.items}
      notificationCount={notifications.total}
      headerActions={
        <Button onClick={() => openMovement()}>
          <Plus strokeWidth={1.5} aria-hidden />
          <span className="sr-only md:not-sr-only">Nouveau mouvement</span>
        </Button>
      }
      products={products}
      actions={actions}
      onProductSearch={onProductSearch}
      onLogout={() => void logout()}
    >
      {children}
    </AppShell>
  );
}

/**
 * The app shell wired to the real session: name, role, logout, ⌘K pages and actions of
 * the role, the live bell and the movement sheet (header button, ⌘K, product page).
 */
export function SignedInShell({
  user,
  children,
}: {
  user: SessionUser;
  children: React.ReactNode;
}) {
  return (
    <SessionProvider user={user}>
      <MovementSheetProvider>
        <Shell user={user}>{children}</Shell>
      </MovementSheetProvider>
    </SessionProvider>
  );
}
