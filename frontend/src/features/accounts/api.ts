import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, fetchAll } from "@/lib/api/client";
import type { Account, AccountCreate, AccountUpdate } from "@/lib/api/types";
import { invalidateLedger, keys } from "@/lib/query/client";

const base = "/api/v1/accounts";

/** Every account, archived included (lookups need archived names too). Bounded per user. */
export function useAccounts() {
  return useQuery({ queryKey: [...keys.accounts, "all"], queryFn: () => fetchAll<Account>(base) });
}

export function useAccount(id: string | undefined) {
  return useQuery({
    queryKey: [...keys.accounts, "one", id],
    queryFn: () => api<Account>(`${base}/${id ?? ""}`),
    enabled: !!id,
  });
}

export function useAccountMutations() {
  const qc = useQueryClient();
  const done = () => invalidateLedger(qc);
  return {
    create: useMutation({
      mutationFn: (body: AccountCreate) => api<Account>(base, { method: "POST", body }),
      onSuccess: done,
    }),
    update: useMutation({
      mutationFn: ({ id, body }: { id: string; body: AccountUpdate }) =>
        api<Account>(`${base}/${id}`, { method: "PATCH", body }),
      onSuccess: done,
    }),
    archive: useMutation({
      mutationFn: ({ id, archived }: { id: string; archived: boolean }) =>
        api<Account>(`${base}/${id}/${archived ? "archive" : "unarchive"}`, { method: "POST" }),
      onSuccess: done,
    }),
    remove: useMutation({
      mutationFn: (id: string) => api<undefined>(`${base}/${id}`, { method: "DELETE" }),
      onSuccess: done,
    }),
  };
}
