import { Suspense } from "react";

import { SupplierDetailView, SupplierSkeleton } from "@/features/catalog/supplier-views";

export const metadata = { title: "Fournisseur" };

export default function SupplierPage() {
  return (
    <Suspense fallback={<SupplierSkeleton />}>
      <SupplierDetailView />
    </Suspense>
  );
}
