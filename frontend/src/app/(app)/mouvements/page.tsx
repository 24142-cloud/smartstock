import { Suspense } from "react";

import { MovementsView } from "@/features/movements/movements-view";

export const metadata = { title: "Mouvements" };

export default function MovementsPage() {
  return (
    // The table state lives in the URL (read in the browser).
    <Suspense>
      <MovementsView />
    </Suspense>
  );
}
