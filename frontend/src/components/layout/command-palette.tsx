"use client";

import { UserRound, type LucideIcon } from "lucide-react";
import { useRouter } from "next/navigation";

import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
} from "@/components/ui/command";

import { ACCOUNT_PATH, navGroupsFor, type Role } from "./nav";

export type PaletteProduct = { id: string; name: string; reference: string; meta?: string };
export type PaletteAction = { id: string; label: string; icon: LucideIcon; onSelect: () => void };

/** ⌘K palette: actions, pages of the role and products, filtered as you type. */
export function CommandPalette({
  open,
  onOpenChange,
  role,
  products,
  actions,
  includeUnbuilt = false,
  onSearchChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  role: Role;
  products: PaletteProduct[];
  actions: PaletteAction[];
  /** Lists the pages of later phases too (the /design preview only). */
  includeUnbuilt?: boolean;
  /** Called with the typed text, to search the products on the server. */
  onSearchChange?: (search: string) => void;
}) {
  const router = useRouter();
  const run = (callback: () => void) => {
    onOpenChange(false);
    callback();
  };

  return (
    <CommandDialog open={open} onOpenChange={onOpenChange} className="sm:max-w-xl">
      <CommandInput
        placeholder="Rechercher une page, un produit ou une action…"
        onValueChange={onSearchChange}
      />
      <CommandList className="max-h-96">
        <CommandEmpty>Aucun résultat.</CommandEmpty>
        {actions.length > 0 ? (
          <CommandGroup heading="Actions">
            {actions.map((action) => (
              <CommandItem
                key={action.id}
                value={action.label}
                onSelect={() => run(action.onSelect)}
              >
                <action.icon strokeWidth={1.5} aria-hidden />
                {action.label}
              </CommandItem>
            ))}
          </CommandGroup>
        ) : null}
        <CommandSeparator />
        <CommandGroup heading="Pages">
          {navGroupsFor(role, { includeUnbuilt }).flatMap((group) =>
            group.items.map((item) => (
              <CommandItem
                key={item.href}
                value={`${item.title} ${group.title}`}
                onSelect={() => run(() => router.push(item.href))}
              >
                <item.icon strokeWidth={1.5} aria-hidden />
                {item.title}
                <span className="ml-auto text-xs text-muted-foreground">{group.title}</span>
              </CommandItem>
            )),
          )}
          <CommandItem
            value="Mon compte profil mot de passe"
            onSelect={() => run(() => router.push(ACCOUNT_PATH))}
          >
            <UserRound strokeWidth={1.5} aria-hidden />
            Mon compte
          </CommandItem>
        </CommandGroup>
        {products.length > 0 ? (
          <>
            <CommandSeparator />
            <CommandGroup heading="Produits">
              {products.map((product) => (
                <CommandItem
                  key={product.id}
                  value={`${product.name} ${product.reference}`}
                  onSelect={() => run(() => router.push(`/produits/${product.id}`))}
                >
                  <span className="font-mono text-xs text-muted-foreground">
                    {product.reference}
                  </span>
                  <span className="truncate">{product.name}</span>
                  {product.meta ? (
                    <span className="ml-auto text-xs text-muted-foreground tabular-nums">
                      {product.meta}
                    </span>
                  ) : null}
                </CommandItem>
              ))}
            </CommandGroup>
          </>
        ) : null}
      </CommandList>
    </CommandDialog>
  );
}
