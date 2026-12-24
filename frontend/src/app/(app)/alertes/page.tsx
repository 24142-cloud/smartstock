import { Suspense } from "react";

import { AlertsView } from "@/features/alerts/alerts-view";

export const metadata = { title: "Alertes" };

export default function AlertsPage() {
  return (
    // The table state lives in the URL (read in the browser).
    <Suspense>
      <AlertsView />
    </Suspense>
  );
}
