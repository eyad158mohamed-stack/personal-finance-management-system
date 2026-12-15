/**
 * Typed contracts of the PFMS API v1, written from the backend's Pydantic schemas
 * (app/<module>/schemas.py). See docs/frontend/integration-spec.md. Money is always a decimal
 * string with two places ("12.50"); it is never converted to a JS number for arithmetic.
 */

export type Money = string;
export type IsoDate = string; // YYYY-MM-DD
export type Month = string; // YYYY-MM
export type Timestamp = string; // RFC 3339 UTC
export type Uuid = string;

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface PageQuery {
  page?: number;
  page_size?: number;
}

// Auth and users (E-01 to E-11)
export interface TokenPair {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  refresh_token: string;
}
export interface UserProfile {
  id: Uuid;
  email: string;
  full_name: string;
  default_currency: string;
  time_zone: string;
  created_at: Timestamp;
  updated_at: Timestamp;
}
export interface RegisterBody {
  email: string;
  password: string;
  full_name: string;
  country?: string;
  default_currency?: string;
}
export interface ProfileUpdate {
  full_name?: string;
  default_currency?: string;
  time_zone?: string;
}

// Accounts (E-12 to E-18)
export const ACCOUNT_TYPES = ["checking", "savings", "cash", "credit_card", "other"] as const;
export type AccountType = (typeof ACCOUNT_TYPES)[number];
export interface Account {
  id: Uuid;
  name: string;
  type: AccountType;
  currency: string;
  opening_balance: Money;
  balance: Money;
  archived: boolean;
  archived_at: Timestamp | null;
  created_at: Timestamp;
  updated_at: Timestamp;
}
export interface AccountCreate {
  name: string;
  type: AccountType;
  currency?: string;
  opening_balance?: Money;
}
export interface AccountUpdate {
  name?: string;
  currency?: string;
}

// Categories (E-29 to E-33)
export type CategoryType = "income" | "expense";
export interface Category {
  id: Uuid;
  name: string;
  type: CategoryType;
  is_system: boolean;
  created_at: Timestamp;
  updated_at: Timestamp;
}

// Transactions (E-19 to E-23)
export type TransactionType = "income" | "expense";
export interface Transaction {
  id: Uuid;
  account_id: Uuid;
  type: TransactionType;
  amount: Money;
  currency: string;
  date: IsoDate;
  category_id: Uuid;
  description: string | null;
  notes: string | null;
  created_at: Timestamp;
  updated_at: Timestamp;
}
export interface TransactionCreate {
  account_id: Uuid;
  type: TransactionType;
  amount: Money;
  date: IsoDate;
  category_id: Uuid;
  description?: string | null;
  notes?: string | null;
}
export type TransactionUpdate = Partial<TransactionCreate>;
export type TransactionSort = "-date" | "date" | "-amount" | "amount";
export interface TransactionQuery extends PageQuery {
  date_from?: IsoDate;
  date_to?: IsoDate;
  account_id?: Uuid;
  category_id?: Uuid;
  type?: TransactionType;
  amount_min?: Money;
  amount_max?: Money;
  q?: string;
  sort?: TransactionSort;
}

// Transfers (E-24 to E-28)
export interface Transfer {
  id: Uuid;
  from_account_id: Uuid;
  to_account_id: Uuid;
  amount: Money;
  currency: string;
  date: IsoDate;
  description: string | null;
  created_at: Timestamp;
  updated_at: Timestamp;
}
export interface TransferCreate {
  from_account_id: Uuid;
  to_account_id: Uuid;
  amount: Money;
  date: IsoDate;
  description?: string | null;
}
export interface TransferUpdate {
  amount?: Money;
  date?: IsoDate;
  description?: string | null;
}
export interface TransferQuery extends PageQuery {
  date_from?: IsoDate;
  date_to?: IsoDate;
  account_id?: Uuid;
  sort?: "-date" | "date";
}

// Budgets (E-34 to E-38)
export type BudgetStatus = "on_track" | "warning" | "exceeded";
export interface Budget {
  id: Uuid;
  category_id: Uuid;
  currency: string;
  month: Month;
  amount: Money;
  spent: Money;
  remaining: Money;
  percentage_used: string;
  status: BudgetStatus;
  created_at: Timestamp;
  updated_at: Timestamp;
}
export interface BudgetCreate {
  category_id: Uuid;
  currency: string;
  month: Month;
  amount: Money;
}
export type BudgetUpdate = Partial<BudgetCreate>;
export interface BudgetQuery extends PageQuery {
  month?: Month;
  currency?: string;
  category_id?: Uuid;
}
export interface CopyResult {
  created: number;
  skipped: number;
}

// Reports (E-40 to E-44). `kind` says which figure family a section holds (FR-REP-00).
export interface CurrencySummary {
  currency: string;
  income: Money;
  expenses: Money;
  net: Money;
}
export interface Summary {
  kind: "performance";
  date_from: IsoDate;
  date_to: IsoDate;
  currencies: CurrencySummary[];
}
export interface CategorySpending {
  currency: string;
  category_id: Uuid;
  category_name: string;
  amount: Money;
  share: string;
}
export interface SpendingByCategory {
  kind: "performance";
  totals: { currency: string; expenses: Money }[];
  items: CategorySpending[];
  total: number;
  page: number;
  page_size: number;
}
export interface MonthlyTrend {
  kind: "performance";
  currencies: { currency: string; months: { month: Month; income: Money; expenses: Money }[] }[];
}
export interface CurrencyBalance {
  currency: string;
  balance: Money;
}
export interface AccountBalance {
  account_id: Uuid;
  name: string;
  currency: string;
  archived: boolean;
  balance: Money;
}
export interface Balances {
  kind: "balance";
  totals: CurrencyBalance[];
  items: AccountBalance[];
  total: number;
  page: number;
  page_size: number;
}
export interface Dashboard {
  month: Month;
  month_summary: { kind: "performance"; currencies: CurrencySummary[] };
  account_balances: {
    kind: "balance";
    totals: CurrencyBalance[];
    items: AccountBalance[];
    total: number;
  };
  budget_status: { kind: "performance"; items: Budget[]; total: number };
}
