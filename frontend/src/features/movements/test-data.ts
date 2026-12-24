import { PRODUCT, SUPPLIER } from "@/features/catalog/test-data";

import type { Movement } from "./api";

/** Movements as the API returns them, for component tests. */
export const MOVEMENT_OUT: Movement = {
  id: 9001,
  product: { id: PRODUCT.id, reference: PRODUCT.reference, name: PRODUCT.name },
  movement_type: "OUT",
  movement_type_display: "Sortie",
  reason: "SALE",
  reason_display: "Vente",
  quantity: 8,
  quantity_after: 34,
  occurred_at: "2026-12-22T10:12:00Z",
  supplier: null,
  purchase_order_line: null,
  created_by: { id: 2, full_name: "Ahmed Vall" },
  comment: "",
  created_at: "2026-12-22T10:12:03Z",
};

export const MOVEMENT_IN: Movement = {
  ...MOVEMENT_OUT,
  id: 9002,
  movement_type: "IN",
  movement_type_display: "Entrée",
  reason: null,
  reason_display: null,
  quantity: 40,
  quantity_after: 42,
  occurred_at: "2026-12-20T08:30:00Z",
  // Entered two days later: the table says when.
  created_at: "2026-12-22T09:00:00Z",
  supplier: { id: SUPPLIER.id, name: SUPPLIER.name },
  comment: '=HYPERLINK("http://exemple.test")',
};
