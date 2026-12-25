import { Suspense } from "react";

import { ForecastsView } from "@/features/forecasts/forecasts-view";

export const metadata = { title: "Prévisions" };

export default function ForecastsPage() {
  return (
    // The table state lives in the URL (read in the browser).
    <Suspense>
      <ForecastsView />
    </Suspense>
  );
}
