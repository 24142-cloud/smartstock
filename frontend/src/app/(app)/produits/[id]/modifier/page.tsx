import { Suspense } from "react";

import { AdminOnly } from "@/features/auth/admin-only";
import { EditProductView, ProductFormSkeleton } from "@/features/catalog/product-form-views";

export const metadata = { title: "Modifier le produit" };

export default function EditProductPage() {
  return (
    <AdminOnly>
      <Suspense fallback={<ProductFormSkeleton />}>
        <EditProductView />
      </Suspense>
    </AdminOnly>
  );
}
