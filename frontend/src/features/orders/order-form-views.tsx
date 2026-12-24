"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { PageHeader } from "@/components/page-header";
import { ErrorPage } from "@/components/states/error-page";
import { ErrorState } from "@/components/states/error-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useProductOptions } from "@/features/catalog/api";
import { useIdParam } from "@/hooks/use-id-param";
import { ApiError } from "@/lib/api/client";

import { useOrder } from "./api";
import { OrderForm } from "./order-form";

export function OrderFormSkeleton() {
  return (
    <div className="flex flex-col gap-6" aria-busy="true">
      <div className="space-y-3">
        <Skeleton className="h-4 w-40" />
        <Skeleton className="h-10 w-72" />
        <Skeleton className="h-5 w-96" />
      </div>
      <Skeleton className="h-150 rounded-xl" />
    </div>
  );
}

function LoadError({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="rounded-xl bg-card shadow-card">
      <ErrorState onRetry={onRetry} />
    </div>
  );
}

const positiveId = (value: string | null) =>
  value && /^\d+$/.test(value) ? Number(value) : undefined;

/**
 * « Nouvelle commande ». `?produit=12` (from an alert) starts with that product and its
 * supplier; `?fournisseur=3` (from a supplier page) with that supplier.
 */
export function NewOrderView() {
  const params = useSearchParams();
  const productId = positiveId(params.get("produit"));
  const supplierId = positiveId(params.get("fournisseur"));
  const products = useProductOptions();

  const header = (
    <PageHeader
      title="Nouvelle commande"
      description="Le stock augmente à la réception, ligne par ligne ; d'ici là les quantités restent « en commande »."
      breadcrumbs={[{ label: "Commandes", href: "/commandes" }, { label: "Nouvelle" }]}
    />
  );
  if (products.isPending) return <OrderFormSkeleton />;
  if (products.isError) {
    return (
      <div className="flex flex-col gap-6">
        {header}
        <LoadError onRetry={() => void products.refetch()} />
      </div>
    );
  }
  const product = productId ? products.data.find((item) => item.id === productId) : undefined;
  return (
    <div className="flex flex-col gap-6">
      {header}
      <OrderForm products={products.data} prefill={{ product, supplier: supplierId }} />
    </div>
  );
}

const NOT_FOUND = (
  <ErrorPage
    code={404}
    title="Commande introuvable"
    description="Cette commande n'existe pas. Revenez à la liste des commandes pour la retrouver."
    action={{ label: "Voir les commandes", href: "/commandes" }}
  />
);

/** « Modifier la commande », while it is still « En attente ». */
export function EditOrderView() {
  const orderId = useIdParam();
  const query = useOrder(orderId);
  const products = useProductOptions();

  if (orderId === null || (query.error instanceof ApiError && query.error.status === 404)) {
    return NOT_FOUND;
  }
  if (query.isPending || products.isPending) return <OrderFormSkeleton />;
  if (query.isError) return <LoadError onRetry={() => void query.refetch()} />;
  if (products.isError) return <LoadError onRetry={() => void products.refetch()} />;

  const order = query.data;
  const crumbs = [
    { label: "Commandes", href: "/commandes" },
    { label: order.number, href: `/commandes/${order.id}` },
    { label: "Modifier" },
  ];
  if (order.status !== "PENDING") {
    return (
      <div className="flex flex-col gap-6">
        <PageHeader title={`Modifier ${order.number}`} breadcrumbs={crumbs} />
        <div role="status" className="rounded-xl bg-card p-6 shadow-card">
          <p className="font-medium">Cette commande ne se modifie plus.</p>
          <p className="mt-1 text-sm text-muted-foreground">
            Une commande se modifie tant qu&apos;elle est en attente : après une première réception,
            ou une fois reçue ou annulée, ses lignes sont figées.
          </p>
          <Button variant="outline" asChild className="mt-4">
            <Link href={`/commandes/${order.id}`}>Revenir à la commande</Link>
          </Button>
        </div>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={`Modifier ${order.number}`}
        description={`Commande en attente chez ${order.supplier.name} : ses lignes sont remplacées par celles-ci.`}
        breadcrumbs={crumbs}
      />
      <OrderForm order={order} products={products.data} />
    </div>
  );
}
