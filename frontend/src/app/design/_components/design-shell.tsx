"use client";

import { ArrowDownToLine, ArrowUpFromLine, SunMoon } from "lucide-react";
import { useTheme } from "next-themes";
import { usePathname } from "next/navigation";
import { createContext, useContext, useState } from "react";
import { toast } from "sonner";

import { AppShell } from "@/components/layout/app-shell";
import { formatQuantity } from "@/lib/format";

import { DEMO_USER, NOTIFICATIONS, PRODUCTS } from "../_data/sample";
import { MovementSheet, type MovementType } from "./movement-sheet";

type DesignContext = { openMovement: (type: MovementType, productId?: string) => void };

const Context = createContext<DesignContext | null>(null);

/** Opens the stock movement sheet from anywhere on /design (buttons, rows, ⌘K). */
export function useDesign(): DesignContext {
  const value = useContext(Context);
  if (!value) throw new Error("useDesign must be used inside DesignShell");
  return value;
}

/** The real AppShell, fed with the sample data of /design. */
export function DesignShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { resolvedTheme, setTheme } = useTheme();
  const [movement, setMovement] = useState<{ type: MovementType; productId?: string } | null>(null);
  const openMovement = (type: MovementType, productId?: string) => setMovement({ type, productId });

  return (
    <Context.Provider value={{ openMovement }}>
      <AppShell
        user={DEMO_USER}
        alertCount={PRODUCTS.filter((product) => product.status !== "ok").length}
        notifications={NOTIFICATIONS}
        products={PRODUCTS.map((product) => ({
          id: product.id,
          name: product.name,
          reference: product.reference,
          meta: `${formatQuantity(product.quantity)} en stock`,
        }))}
        actions={[
          {
            id: "in",
            label: "Enregistrer une entrée",
            icon: ArrowDownToLine,
            onSelect: () => openMovement("IN"),
          },
          {
            id: "out",
            label: "Enregistrer une sortie",
            icon: ArrowUpFromLine,
            onSelect: () => openMovement("OUT"),
          },
          {
            id: "theme",
            label: resolvedTheme === "dark" ? "Passer en thème clair" : "Passer en thème sombre",
            icon: SunMoon,
            onSelect: () => setTheme(resolvedTheme === "dark" ? "light" : "dark"),
          },
        ]}
        onLogout={() => toast.info("Exemple : la déconnexion ramène à la page de connexion.")}
        activeHref={pathname === "/design/exemple" ? "/produits" : undefined}
        previewNav
      >
        {children}
      </AppShell>
      <MovementSheet
        open={movement !== null}
        onOpenChange={(open) => {
          if (!open) setMovement(null);
        }}
        initialType={movement?.type ?? "OUT"}
        initialProductId={movement?.productId}
      />
    </Context.Provider>
  );
}
