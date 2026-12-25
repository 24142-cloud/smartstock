import { Suspense } from "react";

import { ClassificationView } from "@/features/analytics/classification-view";

export const metadata = { title: "Classification ABC/XYZ" };

export default function ClassificationPage() {
  return (
    // The selected cell and the table state live in the URL (read in the browser).
    <Suspense>
      <ClassificationView />
    </Suspense>
  );
}
