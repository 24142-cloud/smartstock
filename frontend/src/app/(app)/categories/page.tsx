import { Suspense } from "react";

import { CategoriesView } from "@/features/catalog/categories-view";

export const metadata = { title: "Catégories" };

export default function CategoriesPage() {
  return (
    // The table state lives in the URL (read in the browser).
    <Suspense>
      <CategoriesView />
    </Suspense>
  );
}
