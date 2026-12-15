import { useMemo } from "react";
import { useAccounts } from "@/features/accounts/api";
import { useCategories } from "@/features/categories/api";
import type { Account, Category } from "@/lib/api/types";

/** Name lookups for ids in transactions, transfers and budgets. */
export function useLookups() {
  const accounts = useAccounts();
  const categories = useCategories();
  return useMemo(() => {
    const accountById = new Map<string, Account>((accounts.data ?? []).map((a) => [a.id, a]));
    const categoryById = new Map<string, Category>((categories.data ?? []).map((c) => [c.id, c]));
    return {
      accounts: accounts.data ?? [],
      categories: categories.data ?? [],
      accountById,
      categoryById,
      accountName: (id: string) => accountById.get(id)?.name ?? "Unknown account",
      categoryName: (id: string) => categoryById.get(id)?.name ?? "Unknown category",
      isLoading: accounts.isLoading || categories.isLoading,
      error: accounts.error ?? categories.error,
      refetch: () => {
        void accounts.refetch();
        void categories.refetch();
      },
    };
  }, [accounts, categories]);
}

/** Currencies present in a list of figures, the preferred one first. */
export function orderCurrencies(currencies: string[], preferred: string): string[] {
  const unique = [...new Set(currencies)].sort();
  return unique.includes(preferred)
    ? [preferred, ...unique.filter((c) => c !== preferred)]
    : unique;
}
