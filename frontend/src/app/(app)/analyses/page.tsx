import { Suspense } from "react";

import { AnalysesView } from "@/features/analytics/analyses-view";

export const metadata = { title: "Analyses" };

export default function AnalysesPage() {
  return (
    // The table state and the open run live in the URL (read in the browser).
    <Suspense>
      <AnalysesView />
    </Suspense>
  );
}
