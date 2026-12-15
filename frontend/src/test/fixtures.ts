/** Dummy data for tests only. Never imported by application code. */
import type {
  Account,
  Budget,
  Category,
  Dashboard,
  Page,
  Transaction,
  UserProfile,
} from "@/lib/api/types";

export const user: UserProfile = {
  id: "00000000-0000-4000-8000-000000000001",
  email: "dana@example.com",
  full_name: "Dana Example",
  default_currency: "EGP",
  time_zone: "UTC",
  created_at: "2026-01-02T10:00:00.000000Z",
  updated_at: "2026-01-02T10:00:00.000000Z",
};

export const account = (over: Partial<Account> = {}): Account => ({
  id: "a1",
  name: "Main checking",
  type: "checking",
  currency: "EGP",
  opening_balance: "1000.00",
  balance: "1500.00",
  archived: false,
  archived_at: null,
  created_at: "2026-01-02T10:00:00.000000Z",
  updated_at: "2026-01-02T10:00:00.000000Z",
  ...over,
});

export const categories: Category[] = [
  {
    id: "c-food",
    name: "Groceries",
    type: "expense",
    is_system: true,
    created_at: "",
    updated_at: "",
  },
  { id: "c-rent", name: "Rent", type: "expense", is_system: false, created_at: "", updated_at: "" },
  {
    id: "c-salary",
    name: "Salary",
    type: "income",
    is_system: true,
    created_at: "",
    updated_at: "",
  },
];

export const transaction = (over: Partial<Transaction> = {}): Transaction => ({
  id: "t1",
  account_id: "a1",
  type: "expense",
  amount: "42.50",
  currency: "EGP",
  date: "2026-12-10",
  category_id: "c-food",
  description: "Weekly shop",
  notes: null,
  created_at: "2026-12-10T10:00:00.000000Z",
  updated_at: "2026-12-10T10:00:00.000000Z",
  ...over,
});

export const budget = (over: Partial<Budget> = {}): Budget => ({
  id: "b1",
  category_id: "c-food",
  currency: "EGP",
  month: "2026-12",
  amount: "500.00",
  spent: "420.00",
  remaining: "80.00",
  percentage_used: "84.00",
  status: "warning",
  created_at: "",
  updated_at: "",
  ...over,
});

export const page = <T>(items: T[]): Page<T> => ({
  items,
  total: items.length,
  page: 1,
  page_size: 100,
});

export const dashboard = (over: Partial<Dashboard> = {}): Dashboard => ({
  month: "2026-12",
  month_summary: {
    kind: "performance",
    currencies: [{ currency: "EGP", income: "3000.00", expenses: "1250.75", net: "1749.25" }],
  },
  account_balances: {
    kind: "balance",
    totals: [{ currency: "EGP", balance: "8123.40" }],
    items: [
      {
        account_id: "a1",
        name: "Main checking",
        currency: "EGP",
        archived: false,
        balance: "8123.40",
      },
    ],
    total: 1,
  },
  budget_status: { kind: "performance", items: [budget()], total: 1 },
  ...over,
});
