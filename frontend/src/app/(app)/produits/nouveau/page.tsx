import { AdminOnly } from "@/features/auth/admin-only";
import { NewProductView } from "@/features/catalog/product-form-views";

export const metadata = { title: "Nouveau produit" };

export default function NewProductPage() {
  return (
    <AdminOnly>
      <NewProductView />
    </AdminOnly>
  );
}
