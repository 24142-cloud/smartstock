import Link from "next/link";

import { Button } from "@/components/ui/button";

/**
 * The designed 403 / 404 / 500 pages: the code, what happened in one sentence, and the
 * way back. Inside the shell when signed in, on the plain background otherwise.
 */
export function ErrorPage({
  code,
  title,
  description,
  action = { label: "Retour à l'accueil", href: "/" },
  secondary,
}: {
  code: 403 | 404 | 500;
  title: string;
  description: string;
  action?: { label: string; href: string } | React.ReactNode;
  secondary?: React.ReactNode;
}) {
  return (
    <section
      aria-labelledby="erreur-titre"
      className="mx-auto flex w-full max-w-xl flex-col items-start gap-6 rounded-xl bg-card p-10 shadow-card"
    >
      <p className="rounded-full bg-muted px-3 py-1 font-mono text-xs font-medium text-foreground/70 tabular-nums">
        Erreur {code}
      </p>
      <div className="space-y-2">
        <h1 id="erreur-titre" className="text-title font-bold">
          {title}
        </h1>
        <p className="text-[0.9375rem] text-muted-foreground">{description}</p>
      </div>
      <div className="flex flex-wrap gap-2">
        {isLink(action) ? (
          <Button asChild>
            <Link href={action.href}>{action.label}</Link>
          </Button>
        ) : (
          action
        )}
        {secondary}
      </div>
    </section>
  );
}

function isLink(action: unknown): action is { label: string; href: string } {
  return typeof action === "object" && action !== null && "href" in action && "label" in action;
}

/** 403 inside the app: the API refused the role (the sidebar does not offer the page). */
export function ForbiddenPage() {
  return (
    <ErrorPage
      code={403}
      title="Accès réservé"
      description="Cette page est réservée aux administrateurs. Si vous en avez besoin, demandez à un administrateur de modifier votre rôle."
    />
  );
}
