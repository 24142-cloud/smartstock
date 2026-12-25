"use client";

import Link from "next/link";

import { ErrorState } from "@/components/states/error-state";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";

import { useRecommendation, type Recommendation } from "./api";
import { RecommendationDetails } from "./recommendation-details";

/**
 * The side sheet of one recommendation: rationale, actions, the values used and the
 * simulation. Opened from a row of /reapprovisionnement (`?recommandation=ID`).
 */
export function RecommendationSheet({
  id,
  today,
  onClose,
  onOrder,
  onDismiss,
}: {
  id: number | null;
  today: string;
  onClose: () => void;
  onOrder: (rec: Recommendation) => void;
  onDismiss: (rec: Recommendation) => void;
}) {
  const query = useRecommendation(id);
  const rec = query.data;
  return (
    <Sheet open={id !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <SheetContent className="w-full gap-0 sm:max-w-xl">
        <SheetHeader className="border-b border-border p-5">
          <SheetTitle className="text-base">{rec ? rec.product.name : "Recommandation"}</SheetTitle>
          <SheetDescription>
            {rec ? (
              <>
                <span className="font-mono">{rec.product.reference}</span> ·{" "}
                {rec.product.supplier.name} ·{" "}
                <Link
                  href={`/produits/${rec.product.id}?onglet=reapprovisionnement`}
                  className="text-link underline underline-offset-2"
                >
                  Fiche produit
                </Link>
              </>
            ) : (
              "Chargement de la recommandation…"
            )}
          </SheetDescription>
        </SheetHeader>
        <div
          className="flex-1 overflow-y-auto p-5 outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset"
          tabIndex={0}
          role="region"
          aria-label="Détail de la recommandation"
        >
          {query.isPending && id !== null ? (
            <div className="flex flex-col gap-4" aria-busy="true">
              <Skeleton className="h-6 w-60" />
              <Skeleton className="h-16 rounded-lg" />
              <Skeleton className="h-80 rounded-xl" />
              <Skeleton className="h-60 rounded-xl" />
            </div>
          ) : query.isError ? (
            <ErrorState onRetry={() => void query.refetch()} />
          ) : rec ? (
            <RecommendationDetails
              rec={rec}
              today={today}
              onOrder={() => onOrder(rec)}
              onDismiss={() => onDismiss(rec)}
            />
          ) : null}
        </div>
      </SheetContent>
    </Sheet>
  );
}
