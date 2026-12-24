import { Suspense } from "react";

import { NewOrderView, OrderFormSkeleton } from "@/features/orders/order-form-views";

export const metadata = { title: "Nouvelle commande" };

export default function NewOrderPage() {
  return (
    // `?produit=` and `?fournisseur=` prefill the form (read in the browser).
    <Suspense fallback={<OrderFormSkeleton />}>
      <NewOrderView />
    </Suspense>
  );
}
