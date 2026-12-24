import { PRODUCT, SUPPLIER } from "@/features/catalog/test-data";
import type { ProductListItem } from "@/features/catalog/api";

import type { LeadTimeStats, PurchaseOrderDetail } from "./api";

/** Order objects as the API returns them, for component tests. */

export const OIL: ProductListItem = {
  ...PRODUCT,
  id: 15,
  reference: "EPI-00015",
  name: "Huile végétale 5 L",
  unit_price: "405.00",
};

/** A product of another supplier: never offered on a Sahel Distribution order. */
export const TEA: ProductListItem = {
  ...PRODUCT,
  id: 40,
  reference: "EPI-00040",
  name: "Thé vert 500 g",
  supplier: { id: 9, name: "Comptoir du Fleuve", is_active: true },
  unit_price: "160.00",
};

export const ORDER: PurchaseOrderDetail = {
  id: 311,
  number: "CMD-2026-0311",
  supplier: { id: SUPPLIER.id, name: SUPPLIER.name },
  status: "PARTIALLY_RECEIVED",
  status_display: "Partiellement reçue",
  is_overdue: false,
  lines_count: 2,
  total_qty: 260,
  received_qty: 120,
  total_cost: "60300.00",
  ordered_at: "2026-12-20T09:00:00Z",
  expected_at: "2026-12-27",
  received_at: null,
  cancelled_at: null,
  created_by: { id: 2, full_name: "Mariem Sall" },
  notes: "",
  lines: [
    {
      id: 901,
      product: { id: PRODUCT.id, reference: PRODUCT.reference, name: PRODUCT.name },
      quantity: 200,
      quantity_received: 120,
      remaining_qty: 80,
      unit_cost: "180.00",
      line_total: "36000.00",
      recommendation_id: null,
    },
    {
      id: 902,
      product: { id: OIL.id, reference: OIL.reference, name: OIL.name },
      quantity: 60,
      quantity_received: 0,
      remaining_qty: 60,
      unit_cost: "405.00",
      line_total: "24300.00",
      recommendation_id: null,
    },
  ],
  receptions: [],
};

export const LEAD_TIME: LeadTimeStats = {
  declared_days: 7,
  measured: { mean_days: 8, std_days: 3, min_days: 5, max_days: 11, sample_size: 3 },
  effective_days: 8,
  source: "HISTORY",
  on_time_rate: "0.667",
  orders_received: 3,
  orders_pending: 1,
  received_value: "120500.00",
  monthly: [],
  period_start: "2026-01-01",
};
