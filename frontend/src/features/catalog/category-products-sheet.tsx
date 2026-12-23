"use client";

import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { formatQuantity } from "@/lib/format";

import { useCategoryProducts, type Category } from "./api";
import { RELATED_LIMIT, RelatedProducts } from "./related-products";

/** Side sheet: the active products of a category (`categories/{id}/products/`). */
export function CategoryProductsSheet({
  category,
  onClose,
}: {
  category: Category | null;
  onClose: () => void;
}) {
  const query = useCategoryProducts(category?.id ?? null, {
    page: 1,
    page_size: RELATED_LIMIT,
    ordering: "name",
  });
  const count = query.data?.count;

  return (
    <Sheet open={category !== null} onOpenChange={(open) => (open ? null : onClose())}>
      <SheetContent className="w-full sm:max-w-md">
        <SheetHeader>
          <SheetTitle>{category?.name}</SheetTitle>
          <SheetDescription>
            {count === undefined
              ? "Produits actifs de la catégorie."
              : `${formatQuantity(count)} ${count > 1 ? "produits actifs" : "produit actif"}.`}
          </SheetDescription>
        </SheetHeader>
        <div className="overflow-y-auto px-4 pb-4">
          <RelatedProducts
            products={query.data?.results}
            count={count}
            isPending={query.isPending}
            isError={query.isError}
            onRetry={() => void query.refetch()}
            allHref={`/produits?categorie=${category?.id ?? ""}`}
            emptyText="Aucun produit actif dans cette catégorie."
          />
        </div>
      </SheetContent>
    </Sheet>
  );
}
