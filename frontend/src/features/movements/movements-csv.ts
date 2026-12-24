import { cell, text, toCsv } from "@/lib/csv";
import { formatDateTime } from "@/lib/format";

import type { Movement } from "./api";

const HEADER = [
  "Date de l'opération",
  "Saisi le",
  "Type",
  "Motif",
  "Référence",
  "Produit",
  "Quantité (variation du stock)",
  "Stock après",
  "Fournisseur",
  "Saisi par",
  "Commentaire",
];

/** Dates as on screen; the signed change of stock as a plain number (« -8 ») to compute with. */
export function movementsToCsv(movements: Movement[]): string {
  return toCsv(
    HEADER,
    movements.map((movement) => [
      cell(formatDateTime(movement.occurred_at)),
      cell(formatDateTime(movement.created_at)),
      cell(movement.movement_type_display),
      cell(movement.reason_display ?? ""),
      text(movement.product.reference),
      text(movement.product.name),
      String(movement.movement_type === "OUT" ? -movement.quantity : movement.quantity),
      String(movement.quantity_after),
      text(movement.supplier?.name ?? ""),
      text(movement.created_by.full_name),
      text(movement.comment),
    ]),
  );
}
