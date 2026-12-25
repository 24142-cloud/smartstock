import { Suspense } from "react";

import { AnomaliesView } from "@/features/anomalies/anomalies-view";

export const metadata = { title: "Anomalies" };

export default function AnomaliesPage() {
  return (
    // The table state lives in the URL (read in the browser).
    <Suspense>
      <AnomaliesView />
    </Suspense>
  );
}
