import { Suspense } from "react";

import { ReplenishmentView } from "@/features/replenishment/replenishment-view";

export const metadata = { title: "Réapprovisionnement" };

export default function ReplenishmentPage() {
  return (
    // The table state lives in the URL (read in the browser).
    <Suspense>
      <ReplenishmentView />
    </Suspense>
  );
}
