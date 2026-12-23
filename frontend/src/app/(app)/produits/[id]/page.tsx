import { Suspense } from "react";

import { ProductDetailSkeleton, ProductDetailView } from "@/features/catalog/product-detail-view";

export const metadata = { title: "Produit" };

export default function ProductPage() {
  return (
    <Suspense fallback={<ProductDetailSkeleton />}>
      <ProductDetailView />
    </Suspense>
  );
}
