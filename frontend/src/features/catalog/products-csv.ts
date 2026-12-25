import { cell, decimal, text, toCsv } from "@/lib/csv";

import type { ProductListItem } from "./api";

const HEADER = [
  "Référence",
  "Produit",
  "Catégorie",
  "Fournisseur",
  "État du stock",
  "Stock",
  "Seuil minimal",
  "Prix unitaire (MRU)",
  "Valeur du stock (MRU)",
  "Classe ABC/XYZ",
];

/** The product list as a French CSV (see `lib/csv.ts`). */
export function productsToCsv(products: ProductListItem[]): string {
  return toCsv(
    HEADER,
    products.map((product) => [
      text(product.reference),
      text(product.name),
      text(product.category.name),
      text(product.supplier.name),
      cell(product.stock_status_display),
      String(product.quantity),
      String(product.min_threshold),
      decimal(product.unit_price),
      decimal(product.stock_value),
      product.abc_class && product.xyz_class ? text(product.abc_class + product.xyz_class) : "",
    ]),
  );
}
