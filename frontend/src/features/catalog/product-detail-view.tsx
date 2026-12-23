"use client";

import { Archive, ArchiveRestore, Pencil } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { GroupedList, GroupedListItem } from "@/components/grouped-list";
import { PageHeader } from "@/components/page-header";
import { ErrorPage } from "@/components/states/error-page";
import { ErrorState } from "@/components/states/error-state";
import { OnPage, StatusBadge, StockStatusBadge, ValuePill } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useIdParam } from "@/hooks/use-id-param";
import { ApiError } from "@/lib/api/client";
import { useSession } from "@/lib/auth/session";
import { formatCurrency, formatDateTime, formatQuantity, formatWholeCurrency } from "@/lib/format";

import { useProduct, type ProductDetail } from "./api";
import { ArchiveProductDialog, useRestore } from "./catalog-dialogs";

export function ProductDetailSkeleton() {
  return (
    <div className="flex flex-col gap-6" aria-busy="true">
      <div className="space-y-3">
        <Skeleton className="h-4 w-40" />
        <Skeleton className="h-10 w-80" />
        <Skeleton className="h-5 w-64" />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Skeleton className="h-72 rounded-xl" />
        <Skeleton className="h-72 rounded-xl" />
      </div>
    </div>
  );
}

function plural(count: number, word: string) {
  return `${formatQuantity(count)} ${count > 1 ? `${word}s` : word}`;
}

function Informations({ product }: { product: ProductDetail }) {
  const ownLeadTime = product.lead_time_days !== null && product.lead_time_days !== undefined;
  return (
    <div className="grid content-start gap-6 lg:grid-cols-2">
      <GroupedList title="Informations">
        <GroupedListItem label="Référence">
          <span className="font-mono text-xs">{product.reference}</span>
        </GroupedListItem>
        <GroupedListItem label="Catégorie">
          <span className="inline-flex items-center gap-2">
            {product.category.name}
            {!product.category.is_active ? (
              <StatusBadge tone="neutral">Archivée</StatusBadge>
            ) : null}
          </span>
        </GroupedListItem>
        <GroupedListItem label="Fournisseur">
          <Link
            href={`/fournisseurs/${product.supplier.id}`}
            className="text-link underline-offset-2 hover:underline"
          >
            {product.supplier.name}
          </Link>
        </GroupedListItem>
        <GroupedListItem
          label="Délai de livraison"
          description={
            ownLeadTime ? "Propre à ce produit." : "Celui du fournisseur, faute de délai propre."
          }
        >
          <ValuePill>{plural(product.effective_lead_time_days, "jour")}</ValuePill>
        </GroupedListItem>
        <GroupedListItem label="Description">
          <span className="max-w-72 text-right whitespace-pre-line">
            {product.description || "Aucune description."}
          </span>
        </GroupedListItem>
      </GroupedList>
      <div className="flex flex-col gap-6">
        <GroupedList
          title="Stock et prix"
          footer="Le stock change uniquement par les mouvements d'entrée, de sortie et d'ajustement."
        >
          <GroupedListItem label="Stock actuel">
            <span className="font-medium text-foreground tabular-nums">
              {plural(product.quantity, "unité")}
            </span>
          </GroupedListItem>
          <GroupedListItem
            label="Seuil minimal"
            description="À ce niveau ou en dessous, le stock est « faible »."
          >
            <span className="tabular-nums">{plural(product.min_threshold, "unité")}</span>
          </GroupedListItem>
          <GroupedListItem label="Prix unitaire">
            <span className="tabular-nums">{formatCurrency(product.unit_price)}</span>
          </GroupedListItem>
          <GroupedListItem label="Valeur du stock" description="Stock actuel × prix unitaire.">
            <span className="tabular-nums">{formatWholeCurrency(product.stock_value)}</span>
          </GroupedListItem>
        </GroupedList>
        <GroupedList title="Suivi">
          <GroupedListItem label="Créé le">
            <span className="tabular-nums">{formatDateTime(product.created_at)}</span>
          </GroupedListItem>
          <GroupedListItem label="Dernière modification">
            <span className="tabular-nums">{formatDateTime(product.updated_at)}</span>
          </GroupedListItem>
        </GroupedList>
      </div>
    </div>
  );
}

/** Product page: header (status, actions) and its information. */
export function ProductDetailView() {
  const productId = useIdParam();
  const query = useProduct(productId);
  const isAdmin = useSession().role === "ADMIN";
  const restore = useRestore();
  const [archiving, setArchiving] = useState(false);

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
  if (query.isPending) return <ProductDetailSkeleton />;
  if (query.isError) {
    return (
      <div className="rounded-xl bg-card shadow-card">
        <ErrorState onRetry={() => void query.refetch()} />
      </div>
    );
  }

  const product = query.data;
  const actions = isAdmin ? (
    <div className="flex flex-wrap gap-2">
      {product.is_active ? (
        <Button variant="outline" onClick={() => setArchiving(true)}>
          <Archive strokeWidth={1.5} aria-hidden />
          Archiver
        </Button>
      ) : (
        <Button variant="outline" onClick={() => void restore("product", product)}>
          <ArchiveRestore strokeWidth={1.5} aria-hidden />
          Restaurer
        </Button>
      )}
      <Button asChild>
        <Link href={`/produits/${product.id}/modifier`}>
          <Pencil strokeWidth={1.5} aria-hidden />
          Modifier
        </Link>
      </Button>
    </div>
  ) : null;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={product.name}
        breadcrumbs={[{ label: "Produits", href: "/produits" }, { label: product.reference }]}
        description={
          <span className="inline-flex flex-wrap items-center gap-2">
            <span className="font-mono text-sm">{product.reference}</span>
            {product.category.name}
            <OnPage>
              <StockStatusBadge status={product.stock_status} />
            </OnPage>
            {!product.is_active ? (
              <OnPage>
                <StatusBadge tone="neutral">Archivé</StatusBadge>
              </OnPage>
            ) : null}
          </span>
        }
        actions={actions}
      />
      <Informations product={product} />
      <ArchiveProductDialog
        product={archiving ? product : null}
        onClose={() => setArchiving(false)}
      />
    </div>
  );
}
