import type { Category, ProductDetail, ProductListItem, Supplier } from "./api";

/** Catalog objects as the API returns them, for component tests. */

export const API = "http://localhost:3000/api/backend";

export function page<T>(results: T[], count = results.length) {
  return { count, next: null, previous: null, results };
}

export const CATEGORY: Category = {
  id: 1,
  name: "Boissons",
  description: "Eaux, jus et sodas",
  is_active: true,
  product_count: 2,
  created_at: "2026-12-01T09:00:00Z",
  updated_at: "2026-12-01T09:00:00Z",
};

export const SUPPLIER: Supplier = {
  id: 3,
  name: "Sahel Distribution",
  contact_person: "Sidi Mohamed",
  phone: "+22236112233",
  email: "contact@sahel-distribution.mr",
  address: "Avenue Gamal Abdel Nasser, Nouakchott",
  lead_time_days: 7,
  is_active: true,
  product_count: 2,
  pending_orders_count: 1,
  created_at: "2026-12-01T09:00:00Z",
  updated_at: "2026-12-01T09:00:00Z",
};

const ref = (object: { id: number; name: string; is_active: boolean }) => ({
  id: object.id,
  name: object.name,
  is_active: object.is_active,
});

export const PRODUCT: ProductListItem = {
  id: 12,
  reference: "BOI-00012",
  name: "Eau minérale 1,5 L (pack de 6)",
  category: ref(CATEGORY),
  supplier: ref(SUPPLIER),
  unit_price: "180.00",
  quantity: 14,
  min_threshold: 20,
  stock_status: "low",
  stock_status_display: "Stock faible",
  stock_value: "2520.00",
  abc_class: "B",
  xyz_class: "Y",
  is_active: true,
};

export const PRODUCT_DETAIL: ProductDetail = {
  ...PRODUCT,
  description: "Pack de six bouteilles",
  lead_time_days: null,
  effective_lead_time_days: 7,
  open_alerts: [],
  quantity_on_order: 0,
  created_at: "2026-12-01T09:00:00Z",
  updated_at: "2026-12-20T14:05:00Z",
};
