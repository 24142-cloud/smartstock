import Link from "next/link";

import { SmartStockWordmark } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";

export const metadata = { title: "Page introuvable" };

export default function NotFound() {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-6 px-6 py-24 text-center">
      <SmartStockWordmark />
      <div className="max-w-sm space-y-2">
        <p className="font-mono text-xs text-muted-foreground">Erreur 404</p>
        <h1 className="text-2xl font-semibold tracking-tight">Page introuvable</h1>
        <p className="text-sm text-muted-foreground">
          Cette adresse ne correspond à aucune page. Vérifiez le lien ou revenez au tableau de bord.
        </p>
      </div>
      <Button asChild>
        <Link href="/tableau-de-bord">Retour au tableau de bord</Link>
      </Button>
    </main>
  );
}
