import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api/client";
import type {
  Balances,
  Dashboard,
  MonthlyTrend,
  SpendingByCategory,
  Summary,
} from "@/lib/api/types";
import { keys } from "@/lib/query/client";

interface Range {
  date_from: string;
  date_to: string;
  currency?: string | undefined;
}

export function useSummary(range: Range) {
  return useQuery({
    queryKey: [...keys.reports, "summary", range],
    queryFn: ({ signal }) =>
      api<Summary>("/api/v1/reports/summary", { query: { ...range }, signal }),
    placeholderData: keepPreviousData,
  });
}

export function useSpendingByCategory(range: Range & { page?: number; page_size?: number }) {
  return useQuery({
    queryKey: [...keys.reports, "spending", range],
    queryFn: ({ signal }) =>
      api<SpendingByCategory>("/api/v1/reports/spending-by-category", {
        query: { page_size: 100, ...range },
        signal,
      }),
    placeholderData: keepPreviousData,
  });
}

export function useMonthlyTrend(months = 12, currency?: string) {
  return useQuery({
    queryKey: [...keys.reports, "trend", months, currency],
    queryFn: ({ signal }) =>
      api<MonthlyTrend>("/api/v1/reports/monthly-trend", { query: { months, currency }, signal }),
  });
}

export function useBalances() {
  return useQuery({
    queryKey: [...keys.reports, "balances"],
    queryFn: ({ signal }) =>
      api<Balances>("/api/v1/reports/balances", { query: { page_size: 100 }, signal }),
  });
}

export function useDashboard() {
  return useQuery({
    queryKey: keys.dashboard,
    queryFn: ({ signal }) => api<Dashboard>("/api/v1/reports/dashboard", { signal }),
  });
}
