import { Suspense } from "react";

import { OrderDetailSkeleton, OrderDetailView } from "@/features/orders/order-detail-view";

export const metadata = { title: "Commande" };

export default function OrderPage() {
  return (
    <Suspense fallback={<OrderDetailSkeleton />}>
      <OrderDetailView />
    </Suspense>
  );
}
