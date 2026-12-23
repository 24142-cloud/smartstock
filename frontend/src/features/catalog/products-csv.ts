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
];

/** A cell for French spreadsheets: `;` separators, so quote what contains one. */
function cell(value: string): string {
  return /[";\n\r]/.test(value) ? `"${value.replaceAll('"', '""')}"` : value;
}

/** "1234.50" → "1234,50": the decimal comma French spreadsheets expect. */
function decimal(value: string): string {
  return value.replace(".", ",");
}

/**
 * The product list as CSV for Excel / LibreOffice in French: `;` separator, decimal
 * comma, UTF-8 with a byte order mark so accents open correctly.
 */
export function productsToCsv(products: ProductListItem[]): string {
  const rows = products.map((product) =>
    [
      product.reference,
      product.name,
      product.category.name,
      product.supplier.name,
      product.stock_status_display,
      String(product.quantity),
      String(product.min_threshold),
      decimal(product.unit_price),
      decimal(product.stock_value),
    ]
      .map(cell)
      .join(";"),
  );
  return `\ufeff${[HEADER.join(";"), ...rows].join("\r\n")}\r\n`;
}

/** Saves `content` as a file from the browser. */
export function downloadFile(content: string, filename: string, type: string) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
