import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type {
  Budget,
  BudgetCreate,
  BudgetQuery,
  BudgetUpdate,
  CopyResult,
  Page,
} from "@/lib/api/types";
import { keys } from "@/lib/query/client";

const base = "/api/v1/budgets";

export function useBudgets(query: BudgetQuery) {
  return useQuery({
    queryKey: [...keys.budgets, "list", query],
    queryFn: ({ signal }) => api<Page<Budget>>(base, { query: { ...query }, signal }),
    placeholderData: keepPreviousData,
  });
}

export function useBudgetMutations() {
  const qc = useQueryClient();
  const done = async () => {
    await qc.invalidateQueries({ queryKey: keys.budgets });
    await qc.invalidateQueries({ queryKey: keys.dashboard });
  };
  return {
    create: useMutation({
      mutationFn: (body: BudgetCreate) => api<Budget>(base, { method: "POST", body }),
      onSuccess: done,
    }),
    update: useMutation({
      mutationFn: ({ id, body }: { id: string; body: BudgetUpdate }) =>
        api<Budget>(`${base}/${id}`, { method: "PATCH", body }),
      onSuccess: done,
    }),
    remove: useMutation({
      mutationFn: (id: string) => api<undefined>(`${base}/${id}`, { method: "DELETE" }),
      onSuccess: done,
    }),
    copy: useMutation({
      mutationFn: (body: { source_month: string; target_month: string }) =>
        api<CopyResult>(`${base}/copy`, { method: "POST", body }),
      onSuccess: done,
    }),
  };
}
