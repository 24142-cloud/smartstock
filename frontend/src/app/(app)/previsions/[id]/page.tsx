import { Suspense } from "react";

import { ProductForecastView } from "@/features/forecasts/product-forecast";

export const metadata = { title: "Prévisions du produit" };

export default function ProductForecastPage() {
  return (
    <Suspense>
      <ProductForecastView />
    </Suspense>
  );
}
