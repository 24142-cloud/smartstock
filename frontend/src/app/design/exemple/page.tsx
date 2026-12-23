import type { Metadata } from "next";

import { ProductsTable } from "../_components/products-table";

export const metadata: Metadata = { title: "Produits (exemple)" };

/** The product list page inside the real shell, on sample data. */
export default function ExamplePage() {
  return <ProductsTable />;
}
