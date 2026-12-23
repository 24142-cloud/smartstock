import { Suspense } from "react";

import { ProductsView } from "@/features/catalog/products-view";

export const metadata = { title: "Produits" };

export default function ProductsPage() {
  return (
    // The table state lives in the URL (read in the browser).
    <Suspense>
      <ProductsView />
    </Suspense>
  );
}
