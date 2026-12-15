import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type {
  Page,
  Transfer,
  TransferCreate,
  TransferQuery,
  TransferUpdate,
} from "@/lib/api/types";
import { invalidateLedger, keys } from "@/lib/query/client";

const base = "/api/v1/transfers";

export function useTransfers(query: TransferQuery) {
  return useQuery({
    queryKey: [...keys.transfers, "list", query],
    queryFn: ({ signal }) => api<Page<Transfer>>(base, { query: { ...query }, signal }),
    placeholderData: keepPreviousData,
  });
}

export function useTransferMutations() {
  const qc = useQueryClient();
  const done = () => invalidateLedger(qc);
  return {
    create: useMutation({
      mutationFn: (body: TransferCreate) => api<Transfer>(base, { method: "POST", body }),
      onSuccess: done,
    }),
    update: useMutation({
      mutationFn: ({ id, body }: { id: string; body: TransferUpdate }) =>
        api<Transfer>(`${base}/${id}`, { method: "PATCH", body }),
      onSuccess: done,
    }),
    remove: useMutation({
      mutationFn: (id: string) => api<undefined>(`${base}/${id}`, { method: "DELETE" }),
      onSuccess: done,
    }),
  };
}
