import { Suspense } from "react";

import { DashboardView } from "@/features/dashboard/dashboard-view";

export const metadata = { title: "Tableau de bord" };

export default function DashboardPage() {
  return (
    // The period lives in the URL (read in the browser).
    <Suspense>
      <DashboardView />
    </Suspense>
  );
}
