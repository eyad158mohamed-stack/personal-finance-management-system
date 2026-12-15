import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, fetchAll } from "@/lib/api/client";
import type { Category, CategoryType } from "@/lib/api/types";
import { invalidateLedger, keys } from "@/lib/query/client";

const base = "/api/v1/categories";

/** System and own categories (E-29). */
export function useCategories() {
  return useQuery({
    queryKey: [...keys.categories, "all"],
    queryFn: () => fetchAll<Category>(base),
    staleTime: 5 * 60_000,
  });
}

export function useCategoryMutations() {
  const qc = useQueryClient();
  const done = async () => {
    await qc.invalidateQueries({ queryKey: keys.categories });
    await invalidateLedger(qc); // reassignment on delete moves transactions and budgets
  };
  return {
    create: useMutation({
      mutationFn: (body: { name: string; type: CategoryType }) =>
        api<Category>(base, { method: "POST", body }),
      onSuccess: done,
    }),
    rename: useMutation({
      mutationFn: ({ id, name }: { id: string; name: string }) =>
        api<Category>(`${base}/${id}`, { method: "PATCH", body: { name } }),
      onSuccess: done,
    }),
    remove: useMutation({
      mutationFn: ({ id, replacementId }: { id: string; replacementId?: string }) =>
        api<undefined>(`${base}/${id}`, {
          method: "DELETE",
          query: { replacement_category_id: replacementId },
        }),
      onSuccess: done,
    }),
  };
}
