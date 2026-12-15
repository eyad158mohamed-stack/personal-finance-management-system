import { QueryClient, type QueryClient as QC } from "@tanstack/react-query";
import { ApiError } from "@/lib/api/errors";

export function createQueryClient(): QC {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        gcTime: 5 * 60_000,
        refetchOnWindowFocus: true,
        // Retry network blips and 5xx once; never retry 4xx (they will not change).
        retry: (count, error) =>
          count < 1 && (!(error instanceof ApiError) || error.isNetwork || error.status >= 500),
      },
      mutations: { retry: false },
    },
  });
}

export const keys = {
  me: ["me"] as const,
  accounts: ["accounts"] as const,
  categories: ["categories"] as const,
  transactions: ["transactions"] as const,
  transfers: ["transfers"] as const,
  budgets: ["budgets"] as const,
  reports: ["reports"] as const,
  dashboard: ["dashboard"] as const,
};

/** Money moved: balances, lists, budgets spent and every report may have changed. */
export function invalidateLedger(qc: QC): Promise<unknown> {
  return Promise.all(
    [
      keys.accounts,
      keys.transactions,
      keys.transfers,
      keys.budgets,
      keys.reports,
      keys.dashboard,
    ].map((queryKey) => qc.invalidateQueries({ queryKey })),
  );
}
