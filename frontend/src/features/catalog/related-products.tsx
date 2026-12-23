"use client";

import { PackageSearch } from "lucide-react";
import Link from "next/link";

import { EmptyState } from "@/components/states/empty-state";
import { ErrorState } from "@/components/states/error-state";
import { StockStatusBadge } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { formatQuantity } from "@/lib/format";

import type { ProductListItem } from "./api";

/** The number of products a compact list shows before « Voir les N produits ». */
export const RELATED_LIMIT = 10;

/**
 * A compact list of the products of a category or a supplier: name, reference, stock and
 * status; the full, filterable list is one click away in « Produits ».
 */
export function RelatedProducts({
  products,
  count,
  isPending,
  isError,
  onRetry,
  allHref,
  emptyText,
}: {
  products: ProductListItem[] | undefined;
  count: number | undefined;
  isPending: boolean;
  isError: boolean;
  onRetry: () => void;
  allHref: string;
  emptyText: string;
}) {
  if (isPending) {
    return (
      <div className="space-y-2" aria-busy="true">
        {Array.from({ length: 5 }, (_, index) => (
          <Skeleton key={index} className="h-14 rounded-lg" />
        ))}
      </div>
    );
  }
  if (isError) return <ErrorState onRetry={onRetry} />;
  if (!products || products.length === 0) {
    return <EmptyState icon={PackageSearch} title={emptyText} />;
  }
  return (
    <div className="flex flex-col gap-3">
      <ul className="divide-y divide-border">
        {products.map((product) => (
          <li key={product.id} className="flex items-center justify-between gap-4 py-2.5">
            <div className="min-w-0">
              <Link
                href={`/produits/${product.id}`}
                className="block truncate text-sm font-medium hover:underline"
              >
                {product.name}
              </Link>
              <p className="font-mono text-xs text-muted-foreground">{product.reference}</p>
            </div>
            <div className="flex shrink-0 items-center gap-3">
              <span className="text-sm tabular-nums">{formatQuantity(product.quantity)}</span>
              <StockStatusBadge status={product.stock_status} />
            </div>
          </li>
        ))}
      </ul>
      {count !== undefined && count > products.length ? (
        <Button variant="outline" asChild className="self-start">
          <Link href={allHref}>Voir les {formatQuantity(count)} produits</Link>
        </Button>
      ) : null}
    </div>
  );
}
