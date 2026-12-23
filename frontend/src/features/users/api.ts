import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, ApiError, unwrap, type Schemas } from "@/lib/api/client";

export type User = Schemas["User"];
export type UserRole = Schemas["RoleEnum"];
export type UserCreateBody = Schemas["UserCreateRequest"];
export type UserUpdateBody = Schemas["PatchedUserUpdateRequest"];

export type UserListFilters = {
  search?: string;
  role?: UserRole;
  is_active?: boolean;
  ordering?: string;
  page: number;
  page_size: number;
};

export const userKeys = {
  all: ["users"] as const,
  lists: () => [...userKeys.all, "list"] as const,
  list: (filters: UserListFilters) => [...userKeys.lists(), filters] as const,
  detail: (id: number) => [...userKeys.all, "detail", id] as const,
};

export function useUsers(filters: UserListFilters) {
  return useQuery({
    queryKey: userKeys.list(filters),
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/v1/users/", { params: { query: filters }, signal })),
    placeholderData: keepPreviousData,
  });
}

export function useUser(id: number | null) {
  return useQuery({
    queryKey: userKeys.detail(id ?? 0),
    queryFn: async ({ signal }) =>
      unwrap(await api.GET("/api/v1/users/{id}/", { params: { path: { id: id ?? 0 } }, signal })),
    enabled: id !== null,
    // A missing account stays missing: no retry on 404.
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 1,
  });
}

/** Every user mutation refreshes the lists (counts, statuses, roles). */
function useInvalidateUsers() {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: userKeys.all });
}

export function useCreateUser() {
  const invalidate = useInvalidateUsers();
  return useMutation({
    mutationFn: async (body: UserCreateBody) => unwrap(await api.POST("/api/v1/users/", { body })),
    onSuccess: invalidate,
  });
}

export function useUpdateUser() {
  const invalidate = useInvalidateUsers();
  return useMutation({
    mutationFn: async ({ id, body }: { id: number; body: UserUpdateBody }) =>
      unwrap(await api.PATCH("/api/v1/users/{id}/", { params: { path: { id } }, body })),
    onSuccess: invalidate,
  });
}

/** « Désactiver » = `DELETE users/{id}/` (the account stays in the history). */
export function useDeactivateUser() {
  const invalidate = useInvalidateUsers();
  return useMutation({
    mutationFn: async (id: number) =>
      unwrap(await api.DELETE("/api/v1/users/{id}/", { params: { path: { id } } })),
    onSuccess: invalidate,
  });
}

export function useSetPassword() {
  return useMutation({
    mutationFn: async ({ id, new_password }: { id: number; new_password: string }) =>
      unwrap(
        await api.POST("/api/v1/users/{id}/set-password/", {
          params: { path: { id } },
          body: { new_password },
        }),
      ),
  });
}
