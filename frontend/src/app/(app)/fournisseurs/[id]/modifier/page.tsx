import { Suspense } from "react";

import { AdminOnly } from "@/features/auth/admin-only";
import { EditSupplierView, SupplierSkeleton } from "@/features/catalog/supplier-views";

export const metadata = { title: "Modifier le fournisseur" };

export default function EditSupplierPage() {
  return (
    <AdminOnly>
      <Suspense fallback={<SupplierSkeleton />}>
        <EditSupplierView />
      </Suspense>
    </AdminOnly>
  );
}
