"use client";

import { ShoppingCart } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { EmptyState } from "@/components/states/empty-state";
import { ErrorState } from "@/components/states/error-state";
import { PriorityBadge, StatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatCurrency, formatQuantity, zonedParts } from "@/lib/format";

import { useProductRecommendation, useRecommendationSummary, type Recommendation } from "./api";
import { CreateOrdersDialog } from "./create-orders-dialog";
import { DismissDialog } from "./dismiss-dialog";
import { dueLabel } from "./labels";
import { RecommendationDetails } from "./recommendation-details";

/** Ordering and dismissing one recommendation (dialogs shared by the tab and the card). */
function useDecisions() {
  const [ordering, setOrdering] = useState<Recommendation | null>(null);
  const [dismissing, setDismissing] = useState<Recommendation | null>(null);
  const dialogs = (
    <>
      {ordering ? (
        <CreateOrdersDialog
          key={ordering.id}
          recommendations={[ordering]}
          open
          onClose={() => setOrdering(null)}
        />
      ) : null}
      <DismissDialog recommendation={dismissing} onClose={() => setDismissing(null)} />
    </>
  );
  return { order: setOrdering, dismiss: setDismissing, dialogs };
}

/** Why there is no recommendation: no run yet, or no expected demand. */
function noRecommendationText(hasRun: boolean): { title: string; description: string } {
  return hasRun
    ? {
        title: "Aucune recommandation pour ce produit",
        description:
          "Le dernier réapprovisionnement ne prévoit aucune demande pour ce produit : rien à commander.",
      }
    : {
        title: "Le réapprovisionnement n'a pas encore été calculé",
        description:
          "Il est calculé chaque nuit après les prévisions, ou lancé par un administrateur depuis Analyses.",
      };
}

/** « Réapprovisionnement » tab: the product's recommendation in the latest run, in full. */
export function ProductReplenishment({ productId }: { productId: number }) {
  const query = useProductRecommendation(productId);
  const summary = useRecommendationSummary();
  const decisions = useDecisions();
  const today = zonedParts(new Date()).day;

  if (query.isPending || summary.isPending) {
    return (
      <div className="grid gap-6 lg:grid-cols-2" aria-busy="true">
        <Skeleton className="h-[34rem] rounded-xl" />
        <Skeleton className="h-[34rem] rounded-xl" />
      </div>
    );
  }
  if (query.isError) {
    return (
      <Card>
        <ErrorState onRetry={() => void query.refetch()} />
      </Card>
    );
  }
  const rec = query.data;
  if (!rec) {
    const text = noRecommendationText(summary.data?.run_id != null);
    return (
      <Card>
        <EmptyState icon={ShoppingCart} title={text.title} description={text.description} />
      </Card>
    );
  }
  return (
    <>
      <RecommendationDetails
        rec={rec}
        today={today}
        layout="split"
        onOrder={() => decisions.order(rec)}
        onDismiss={() => decisions.dismiss(rec)}
      />
      {decisions.dialogs}
    </>
  );
}

/** « Recommandation » card of the overview: what to order and when, with its action. */
export function ProductRecommendationCard({ productId }: { productId: number }) {
  const query = useProductRecommendation(productId);
  const decisions = useDecisions();
  const today = zonedParts(new Date()).day;
  const rec = query.data;

  return (
    <Card>
      <CardHeader>
        <CardTitle>
          <h2>Recommandation</h2>
        </CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {query.isPending ? (
          <div className="flex flex-col gap-3" aria-busy="true">
            <Skeleton className="h-6 w-48" />
            <Skeleton className="h-10" />
            <Skeleton className="h-9 w-40" />
          </div>
        ) : query.isError ? (
          <ErrorState className="py-6" onRetry={() => void query.refetch()} />
        ) : !rec ? (
          <p className="text-sm text-muted-foreground">
            Aucune recommandation de réapprovisionnement pour ce produit.
          </p>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <PriorityBadge priority={rec.priority} />
              {rec.status !== "OPEN" ? (
                <StatusBadge tone={rec.status === "ORDERED" ? "success" : "neutral"}>
                  {rec.status_display}
                </StatusBadge>
              ) : null}
              <span className="text-sm font-semibold tabular-nums">
                {formatQuantity(rec.suggested_qty)} à commander ·{" "}
                {dueLabel(rec.suggested_date, today)} · {formatCurrency(rec.estimated_cost)}
              </span>
            </div>
            <p className="line-clamp-3 text-sm text-pretty text-muted-foreground">
              {rec.rationale}
            </p>
            <div className="flex flex-wrap gap-2">
              {/* The page's primary action stays « Enregistrer une sortie ». */}
              {rec.status === "OPEN" ? (
                <Button variant="outline" onClick={() => decisions.order(rec)}>
                  Créer la commande
                </Button>
              ) : null}
              <Button variant="ghost" asChild>
                <Link href={`/produits/${productId}?onglet=reapprovisionnement`}>
                  Voir le détail
                </Link>
              </Button>
            </div>
          </>
        )}
      </CardContent>
      {decisions.dialogs}
    </Card>
  );
}
