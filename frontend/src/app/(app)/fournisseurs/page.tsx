import { Suspense } from "react";

import { SuppliersView } from "@/features/catalog/suppliers-view";

export const metadata = { title: "Fournisseurs" };

export default function SuppliersPage() {
  return (
    // The table state lives in the URL (read in the browser).
    <Suspense>
      <SuppliersView />
    </Suspense>
  );
}
