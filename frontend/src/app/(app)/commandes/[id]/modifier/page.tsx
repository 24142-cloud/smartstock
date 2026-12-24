import { Suspense } from "react";

import { EditOrderView, OrderFormSkeleton } from "@/features/orders/order-form-views";

export const metadata = { title: "Modifier la commande" };

export default function EditOrderPage() {
  return (
    <Suspense fallback={<OrderFormSkeleton />}>
      <EditOrderView />
    </Suspense>
  );
}
