import { SmartStockWordmark } from "@/components/brand/logo";
import { ErrorPage } from "@/components/states/error-page";

export const metadata = { title: "Page introuvable" };

/** 404 for any address no page matches (outside the shell: the visitor may be signed out). */
export default function NotFound() {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-8 px-4 py-16">
      <SmartStockWordmark />
      <ErrorPage
        code={404}
        title="Page introuvable"
        description="Cette adresse ne correspond à aucune page de SmartStock. Vérifiez le lien, ou repartez de votre page d'accueil."
      />
    </main>
  );
}
