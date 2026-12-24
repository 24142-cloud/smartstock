import { Suspense } from "react";

import { OrdersView } from "@/features/orders/orders-view";

export const metadata = { title: "Commandes" };

export default function OrdersPage() {
  return (
    // The table state lives in the URL (read in the browser).
    <Suspense>
      <OrdersView />
    </Suspense>
  );
}
