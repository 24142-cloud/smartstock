import { Suspense } from "react";

import { AnomalyDetailSkeleton, AnomalyDetailView } from "@/features/anomalies/anomaly-detail-view";

export const metadata = { title: "Anomalie" };

export default function AnomalyPage() {
  return (
    <Suspense fallback={<AnomalyDetailSkeleton />}>
      <AnomalyDetailView />
    </Suspense>
  );
}
