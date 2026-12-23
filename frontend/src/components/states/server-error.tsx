"use client";

import { RotateCw } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";

import { ErrorPage } from "./error-page";

/** The 500 page: what happened, « Réessayer », and the way back. */
export function ServerErrorPage({ onRetry, digest }: { onRetry: () => void; digest?: string }) {
  return (
    <ErrorPage
      code={500}
      title="Une erreur est survenue"
      description={
        "SmartStock n'a pas pu afficher cette page. Réessayez dans un instant ; si le problème continue, signalez-le à votre administrateur" +
        (digest ? ` avec la référence ${digest}.` : ".")
      }
      action={
        <Button onClick={onRetry}>
          <RotateCw strokeWidth={1.5} aria-hidden />
          Réessayer
        </Button>
      }
      secondary={
        <Button variant="outline" asChild>
          <Link href="/">Retour à l&apos;accueil</Link>
        </Button>
      }
    />
  );
}
