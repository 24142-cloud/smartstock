import { AdminOnly } from "@/features/auth/admin-only";
import { NewSupplierView } from "@/features/catalog/supplier-views";

export const metadata = { title: "Nouveau fournisseur" };

export default function NewSupplierPage() {
  return (
    <AdminOnly>
      <NewSupplierView />
    </AdminOnly>
  );
}
