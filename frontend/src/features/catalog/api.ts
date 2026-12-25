import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, ApiError, unwrap, type Schemas } from "@/lib/api/client";

export type Category = Schemas["Category"];
export type Supplier = Schemas["Supplier"];
export type ProductListItem = Schemas["ProductList"];
export type ProductDetail = Schemas["ProductDetail"];
export type CategoryBody = Schemas["PatchedCategoryUpdateRequest"];
export type SupplierBody = Schemas["PatchedSupplierUpdateRequest"];
export type ProductBody = Schemas["PatchedProductUpdateRequest"];
export type StockStatusValue = ProductListItem["stock_status"];

type Page<T> = { count: number; next?: string | null; results: T[] };

export type ProductFilters = {
  search?: string;
  category?: number[];
  supplier?: number[];
  stock_status?: string;
  abc_class?: string[];
  xyz_class?: string[];
  is_active?: boolean;
  ordering?: string;
  page: number;
  page_size: number;
};

export type CategoryFilters = {
  search?: string;
  is_active?: boolean;
  ordering?: string;
  page: number;
  page_size: number;
};

export type SupplierFilters = CategoryFilters;

export const catalogKeys = {
  all: ["catalog"] as const,
  categories: () => [...catalogKeys.all, "categories"] as const,
  categoryList: (filters: CategoryFilters) =>
    [...catalogKeys.categories(), "list", filters] as const,
  categoryOptions: () => [...catalogKeys.categories(), "options"] as const,
  categoryProducts: (id: number, filters: ProductFilters) =>
    [...catalogKeys.categories(), id, "products", filters] as const,
  suppliers: () => [...catalogKeys.all, "suppliers"] as const,
  supplierList: (filters: SupplierFilters) =>
    [...catalogKeys.suppliers(), "list", filters] as const,
  supplierOptions: () => [...catalogKeys.suppliers(), "options"] as const,
  supplier: (id: number) => [...catalogKeys.suppliers(), "detail", id] as const,
  products: () => [...catalogKeys.all, "products"] as const,
  productList: (filters: ProductFilters) => [...catalogKeys.products(), "list", filters] as const,
  product: (id: number) => [...catalogKeys.products(), "detail", id] as const,
  productOptions: () => [...catalogKeys.products(), "options"] as const,
};

/** A missing object stays missing: no retry on 404. */
const noRetryOn404 = (count: number, error: unknown) =>
  !(error instanceof ApiError && error.status === 404) && count < 1;

/** Every page of a list, 100 at a time (filter options, CSV export). */
export async function fetchAllPages<T>(load: (page: number) => Promise<Page<T>>): Promise<T[]> {
  const items: T[] = [];
  for (let page = 1; ; page += 1) {
    const result = await load(page);
    items.push(...result.results);
    if (!result.next) return items;
  }
}

// ─── Products ─────────────────────────────────────────────────────────

export async function loadProducts(filters: ProductFilters, signal?: AbortSignal) {
  return unwrap(await api.GET("/api/v1/products/", { params: { query: filters }, signal }));
}

export function useProducts(filters: ProductFilters) {
  return useQuery({
    queryKey: catalogKeys.productList(filters),
    queryFn: ({ signal }) => loadProducts(filters, signal),
    placeholderData: keepPreviousData,
  });
}

export function useProduct(id: number | null) {
  return useQuery({
    queryKey: catalogKeys.product(id ?? 0),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/products/{id}/", { params: { path: { id: id ?? 0 } }, signal }),
      ),
    enabled: id !== null,
    retry: noRetryOn404,
  });
}

/**
 * Every active product with its current stock, by name: the movement sheet's picker.
 * Refreshed with the catalog after each movement (`catalogKeys.all`).
 */
export function useProductOptions(enabled = true) {
  return useQuery({
    queryKey: catalogKeys.productOptions(),
    queryFn: ({ signal }) =>
      fetchAllPages((page) => loadProducts({ page, page_size: 100, ordering: "name" }, signal)),
    staleTime: 30_000,
    enabled,
  });
}

// ─── Categories ───────────────────────────────────────────────────────

export function useCategories(filters: CategoryFilters) {
  return useQuery({
    queryKey: catalogKeys.categoryList(filters),
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/v1/categories/", { params: { query: filters }, signal })),
    placeholderData: keepPreviousData,
  });
}

/** Every active category, by name: filter options and the product form's picker. */
export function useCategoryOptions() {
  return useQuery({
    queryKey: catalogKeys.categoryOptions(),
    queryFn: ({ signal }) =>
      fetchAllPages(async (page) =>
        unwrap(
          await api.GET("/api/v1/categories/", {
            params: { query: { page, page_size: 100, ordering: "name" } },
            signal,
          }),
        ),
      ),
    staleTime: 60_000,
  });
}

export function useCategoryProducts(id: number | null, filters: ProductFilters) {
  return useQuery({
    queryKey: catalogKeys.categoryProducts(id ?? 0, filters),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/categories/{id}/products/", {
          params: { path: { id: id ?? 0 }, query: filters },
          signal,
        }),
      ),
    enabled: id !== null,
    placeholderData: keepPreviousData,
  });
}

// ─── Suppliers ────────────────────────────────────────────────────────

export function useSuppliers(filters: SupplierFilters) {
  return useQuery({
    queryKey: catalogKeys.supplierList(filters),
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/v1/suppliers/", { params: { query: filters }, signal })),
    placeholderData: keepPreviousData,
  });
}

/** Every active supplier, by name: filter options and the product form's picker. */
export function useSupplierOptions() {
  return useQuery({
    queryKey: catalogKeys.supplierOptions(),
    queryFn: ({ signal }) =>
      fetchAllPages(async (page) =>
        unwrap(
          await api.GET("/api/v1/suppliers/", {
            params: { query: { page, page_size: 100, ordering: "name" } },
            signal,
          }),
        ),
      ),
    staleTime: 60_000,
  });
}

export function useSupplier(id: number | null) {
  return useQuery({
    queryKey: catalogKeys.supplier(id ?? 0),
    queryFn: async ({ signal }) =>
      unwrap(
        await api.GET("/api/v1/suppliers/{id}/", { params: { path: { id: id ?? 0 } }, signal }),
      ),
    enabled: id !== null,
    retry: noRetryOn404,
  });
}

// ─── Mutations ────────────────────────────────────────────────────────

/**
 * Any catalog write refreshes the whole catalog: a product changes the counts of its
 * category and supplier, an archived category leaves the product form's picker.
 */
function useInvalidateCatalog() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: catalogKeys.all });
}

export function useCreateCategory() {
  const invalidate = useInvalidateCatalog();
  return useMutation({
    mutationFn: async (body: Schemas["CategoryCreateRequest"]) =>
      unwrap(await api.POST("/api/v1/categories/", { body })),
    onSuccess: invalidate,
  });
}

export function useUpdateCategory() {
  const invalidate = useInvalidateCatalog();
  return useMutation({
    mutationFn: async ({ id, body }: { id: number; body: CategoryBody }) =>
      unwrap(await api.PATCH("/api/v1/categories/{id}/", { params: { path: { id } }, body })),
    onSuccess: invalidate,
  });
}

export function useCreateSupplier() {
  const invalidate = useInvalidateCatalog();
  return useMutation({
    mutationFn: async (body: Schemas["SupplierCreateRequest"]) =>
      unwrap(await api.POST("/api/v1/suppliers/", { body })),
    onSuccess: invalidate,
  });
}

export function useUpdateSupplier() {
  const invalidate = useInvalidateCatalog();
  return useMutation({
    mutationFn: async ({ id, body }: { id: number; body: SupplierBody }) =>
      unwrap(await api.PATCH("/api/v1/suppliers/{id}/", { params: { path: { id } }, body })),
    onSuccess: invalidate,
  });
}

export function useCreateProduct() {
  const invalidate = useInvalidateCatalog();
  return useMutation({
    mutationFn: async (body: Schemas["ProductCreateRequest"]) =>
      unwrap(await api.POST("/api/v1/products/", { body })),
    onSuccess: invalidate,
  });
}

export function useUpdateProduct() {
  const invalidate = useInvalidateCatalog();
  return useMutation({
    mutationFn: async ({ id, body }: { id: number; body: ProductBody }) =>
      unwrap(await api.PATCH("/api/v1/products/{id}/", { params: { path: { id } }, body })),
    onSuccess: invalidate,
  });
}

/** `DELETE`: `archived` is true when the object had history and was archived (200). */
export type DeleteOutcome = { archived: boolean };

async function outcome(result: { error?: unknown; response: Response }): Promise<DeleteOutcome> {
  unwrap({ ...result, data: undefined });
  return { archived: result.response.status === 200 };
}

export function useDeleteCategory() {
  const invalidate = useInvalidateCatalog();
  return useMutation({
    mutationFn: async (id: number) =>
      outcome(await api.DELETE("/api/v1/categories/{id}/", { params: { path: { id } } })),
    onSuccess: invalidate,
  });
}

export function useDeleteSupplier() {
  const invalidate = useInvalidateCatalog();
  return useMutation({
    mutationFn: async (id: number) =>
      outcome(await api.DELETE("/api/v1/suppliers/{id}/", { params: { path: { id } } })),
    onSuccess: invalidate,
  });
}
