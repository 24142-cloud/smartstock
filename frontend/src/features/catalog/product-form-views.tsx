"use client";

import { PageHeader } from "@/components/page-header";
import { ErrorPage } from "@/components/states/error-page";
import { ErrorState } from "@/components/states/error-state";
import { Skeleton } from "@/components/ui/skeleton";
import { useIdParam } from "@/hooks/use-id-param";
import { ApiError } from "@/lib/api/client";

import { useProduct } from "./api";
import { ProductForm } from "./product-form";

export function ProductFormSkeleton() {
  return (
    <div className="flex flex-col gap-6" aria-busy="true">
      <div className="space-y-3">
        <Skeleton className="h-4 w-40" />
        <Skeleton className="h-10 w-72" />
        <Skeleton className="h-5 w-56" />
      </div>
      <Skeleton className="h-150 rounded-xl" />
    </div>
  );
}

export function NewProductView() {
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Nouveau produit"
        description="Le produit est créé avec un stock de 0 ; enregistrez ensuite une entrée."
        breadcrumbs={[{ label: "Produits", href: "/produits" }, { label: "Nouveau" }]}
      />
      <ProductForm />
    </div>
  );
}

export function EditProductView() {
  const productId = useIdParam();
  const query = useProduct(productId);

  if (productId === null || (query.error instanceof ApiError && query.error.status === 404)) {
    return (
      <ErrorPage
        code={404}
        title="Produit introuvable"
        description="Ce produit n'existe pas. Revenez au catalogue pour le retrouver."
        action={{ label: "Voir les produits", href: "/produits" }}
      />
    );
  }
  if (query.isPending) return <ProductFormSkeleton />;
  if (query.isError) {
    return (
      <div className="rounded-xl bg-card shadow-card">
        <ErrorState onRetry={() => void query.refetch()} />
      </div>
    );
  }
  const product = query.data;
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={`Modifier ${product.name}`}
        description={<span className="font-mono text-sm">{product.reference}</span>}
        breadcrumbs={[
          { label: "Produits", href: "/produits" },
          { label: product.reference, href: `/produits/${product.id}` },
          { label: "Modifier" },
        ]}
      />
      <ProductForm product={product} />
    </div>
  );
}
