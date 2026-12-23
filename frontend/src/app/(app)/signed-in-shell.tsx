"use client";

import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { AppShell } from "@/components/layout/app-shell";
import type { PaletteAction, PaletteProduct } from "@/components/layout/command-palette";
import { catalogKeys, loadProducts } from "@/features/catalog/api";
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

/** The app shell wired to the real session: name, role, logout, ⌘K pages of the role. */
export function SignedInShell({
  user,
  children,
}: {
  user: SessionUser;
  children: React.ReactNode;
}) {
  useProxyNotice();
  const logout = useLogout();
  const router = useRouter();
  const [products, onProductSearch] = usePaletteProducts();
  const actions: PaletteAction[] =
    user.role === "ADMIN"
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
      : [];
  return (
    <SessionProvider user={user}>
      <AppShell
        user={{ fullName: user.full_name || user.email, email: user.email, role: user.role }}
        // Alert counts and notifications arrive with alerts (Phase 5, Part B).
        alertCount={0}
        products={products}
        actions={actions}
        onProductSearch={onProductSearch}
        onLogout={() => void logout()}
      >
        {children}
      </AppShell>
    </SessionProvider>
  );
}
