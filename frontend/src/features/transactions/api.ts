import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type {
  Page,
  Transaction,
  TransactionCreate,
  TransactionQuery,
  TransactionUpdate,
} from "@/lib/api/types";
import { invalidateLedger, keys } from "@/lib/query/client";

const base = "/api/v1/transactions";

export function useTransactions(query: TransactionQuery) {
  return useQuery({
    queryKey: [...keys.transactions, "list", query],
    queryFn: ({ signal }) => api<Page<Transaction>>(base, { query: { ...query }, signal }),
    placeholderData: keepPreviousData,
  });
}

export function useTransactionMutations() {
  const qc = useQueryClient();
  const done = () => invalidateLedger(qc);
  return {
    create: useMutation({
      mutationFn: (body: TransactionCreate) => api<Transaction>(base, { method: "POST", body }),
      onSuccess: done,
    }),
    update: useMutation({
      mutationFn: ({ id, body }: { id: string; body: TransactionUpdate }) =>
        api<Transaction>(`${base}/${id}`, { method: "PATCH", body }),
      onSuccess: done,
    }),
    remove: useMutation({
      mutationFn: (id: string) => api<undefined>(`${base}/${id}`, { method: "DELETE" }),
      onSuccess: done,
    }),
  };
}
