import { BarChart3, PiggyBank, Wallet } from "lucide-react";
import { useMemo, useState } from "react";
import { BudgetBar, BudgetStatusBadge } from "@/components/budget-progress";
import { CategoryBars } from "@/components/charts/category-bars";
import { TrendChart, TrendLegend } from "@/components/charts/trend-chart";
import { Money } from "@/components/money";
import { PageHeader } from "@/components/page-header";
import { Pagination } from "@/components/pagination";
import { EmptyState, ErrorState } from "@/components/states";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useBudgets } from "@/features/budgets/api";
import { useUser } from "@/lib/auth/auth-context";
import {
  addMonths,
  formatDate,
  formatMonth,
  monthOf,
  monthRange,
  todayIn,
} from "@/lib/format/dates";
import { env } from "@/lib/env";
import { orderCurrencies, useLookups } from "@/lib/lookups";
import { useBalances, useMonthlyTrend, useSpendingByCategory, useSummary } from "./api";

type Period = "this-month" | "last-month" | "last-3" | "this-year" | "custom";

function rangeFor(period: Period, today: string, custom: { from: string; to: string }) {
  const month = monthOf(today);
  switch (period) {
    case "this-month":
      return { from: `${month}-01`, to: today };
    case "last-month":
      return monthRange(addMonths(month, -1));
    case "last-3":
      return { from: `${addMonths(month, -2)}-01`, to: today };
    case "this-year":
      return { from: `${today.slice(0, 4)}-01-01`, to: today };
    case "custom":
      return custom;
  }
}

export function ReportsPage() {
  const user = useUser();
  const today = todayIn(user.time_zone);
  const [period, setPeriod] = useState<Period>("this-month");
  const [custom, setCustom] = useState({ from: `${monthOf(today)}-01`, to: today });
  const [currencyPick, setCurrencyPick] = useState<string | null>(null);
  const range = rangeFor(period, today, custom);
  const validRange = range.from <= range.to;

  const balances = useBalances();
  const currencies = useMemo(
    () =>
      orderCurrencies(
        [...(balances.data?.totals.map((t) => t.currency) ?? []), user.default_currency],
        user.default_currency,
      ),
    [balances.data, user.default_currency],
  );
  const currency = currencyPick ?? currencies[0] ?? user.default_currency;

  return (
    <>
      <PageHeader
        title="Reports"
        description="Performance figures count only income and expenses. Balances include opening balances and transfers. Currencies are never mixed."
      />
      <Card className="mb-4 flex flex-wrap items-center gap-2 p-3">
        <Select
          aria-label="Period"
          className="w-auto"
          value={period}
          onChange={(e) => setPeriod(e.target.value as Period)}
        >
          <option value="this-month">This month</option>
          <option value="last-month">Last month</option>
          <option value="last-3">Last 3 months</option>
          <option value="this-year">This year</option>
          <option value="custom">Custom range</option>
        </Select>
        {period === "custom" ? (
          <>
            <Input
              type="date"
              aria-label="From"
              className="w-auto"
              value={custom.from}
              max={custom.to}
              onChange={(e) => setCustom((c) => ({ ...c, from: e.target.value }))}
            />
            <Input
              type="date"
              aria-label="To"
              className="w-auto"
              value={custom.to}
              min={custom.from}
              onChange={(e) => setCustom((c) => ({ ...c, to: e.target.value }))}
            />
          </>
        ) : (
          <span className="text-fg-muted text-[13px]">
            {formatDate(range.from)} – {formatDate(range.to)}
          </span>
        )}
        <Select
          aria-label="Currency"
          className="ml-auto w-auto"
          value={currency}
          onChange={(e) => setCurrencyPick(e.target.value)}
        >
          {[...new Set([...currencies, ...env.currencies])].map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </Select>
      </Card>

      {!validRange ? (
        <Card>
          <EmptyState icon={<BarChart3 />} title="Pick a start date on or before the end date" />
        </Card>
      ) : (
        <div className="grid gap-4">
          <SummarySection from={range.from} to={range.to} currency={currency} />
          <div className="grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
            <TrendSection currency={currency} />
            <CategorySection from={range.from} to={range.to} currency={currency} />
          </div>
          <div className="grid gap-4 lg:grid-cols-2">
            <BudgetSection month={monthOf(range.to)} currency={currency} />
            <BalancesSection />
          </div>
        </div>
      )}
    </>
  );
}

function SummarySection({ from, to, currency }: { from: string; to: string; currency: string }) {
  const summary = useSummary({ date_from: from, date_to: to, currency });
  const row = summary.data?.currencies.find((c) => c.currency === currency);
  const cells = [
    { label: "Income", value: row?.income ?? "0.00" },
    { label: "Expenses", value: row?.expenses ?? "0.00" },
  ];
  return (
    <Card
      className="divide-line grid grid-cols-1 divide-y sm:grid-cols-3 sm:divide-x sm:divide-y-0"
      aria-busy={summary.isFetching}
    >
      {summary.isError ? (
        <div className="sm:col-span-3">
          <ErrorState error={summary.error} onRetry={() => void summary.refetch()} />
        </div>
      ) : (
        <>
          {cells.map((c) => (
            <div key={c.label} className="p-5">
              <p className="text-fg-muted text-[13px]">{c.label}</p>
              {summary.isPending ? (
                <Skeleton className="mt-2 h-7 w-32" />
              ) : (
                <p className="mt-1.5 text-xl font-semibold">
                  <Money amount={c.value} currency={currency} />
                </p>
              )}
            </div>
          ))}
          <div className="p-5">
            <p className="text-fg-muted text-[13px]">Net (income minus expenses)</p>
            {summary.isPending ? (
              <Skeleton className="mt-2 h-7 w-32" />
            ) : (
              <p className="mt-1.5 text-xl font-semibold">
                <Money amount={row?.net ?? "0.00"} currency={currency} tone="flow" sign="always" />
              </p>
            )}
          </div>
        </>
      )}
    </Card>
  );
}

function TrendSection({ currency }: { currency: string }) {
  const trend = useMonthlyTrend(12, currency);
  const months = trend.data?.currencies.find((c) => c.currency === currency)?.months ?? [];
  const hasActivity = months.some((m) => m.income !== "0.00" || m.expenses !== "0.00");
  return (
    <Card>
      <CardHeader
        title="Monthly cash flow"
        description="Last 12 months, months without activity show zero"
        action={<TrendLegend />}
      />
      <CardBody>
        {trend.isPending ? (
          <Skeleton className="h-72" />
        ) : trend.isError ? (
          <ErrorState error={trend.error} onRetry={() => void trend.refetch()} />
        ) : !hasActivity ? (
          <EmptyState
            icon={<BarChart3 />}
            title={`No ${currency} income or expenses in the last 12 months`}
          />
        ) : (
          <>
            <TrendChart data={months} currency={currency} height={280} />
            <details className="mt-3 text-[13px]">
              <summary className="text-fg-muted hover:text-fg cursor-pointer">
                Show as table
              </summary>
              <table className="mt-2 w-full text-left">
                <thead className="text-fg-muted text-xs">
                  <tr>
                    <th scope="col" className="py-1.5 font-medium">
                      Month
                    </th>
                    <th scope="col" className="py-1.5 text-right font-medium">
                      Income
                    </th>
                    <th scope="col" className="py-1.5 text-right font-medium">
                      Expenses
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-line divide-y">
                  {months.map((m) => (
                    <tr key={m.month}>
                      <td className="py-1.5">{formatMonth(m.month)}</td>
                      <td className="py-1.5 text-right">
                        <Money amount={m.income} currency={currency} />
                      </td>
                      <td className="py-1.5 text-right">
                        <Money amount={m.expenses} currency={currency} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </details>
          </>
        )}
      </CardBody>
    </Card>
  );
}

function CategorySection({ from, to, currency }: { from: string; to: string; currency: string }) {
  const [page, setPage] = useState(1);
  const spending = useSpendingByCategory({
    date_from: from,
    date_to: to,
    currency,
    page,
    page_size: 10,
  });
  const total = spending.data?.totals.find((t) => t.currency === currency);
  return (
    <Card>
      <CardHeader
        title="Spending by category"
        description={
          total ? (
            <>
              Total <Money amount={total.expenses} currency={currency} />
            </>
          ) : (
            "Expenses only"
          )
        }
      />
      <CardBody>
        {spending.isPending ? (
          <Skeleton className="h-64" />
        ) : spending.isError ? (
          <ErrorState error={spending.error} onRetry={() => void spending.refetch()} />
        ) : spending.data.items.length === 0 ? (
          <EmptyState icon={<PiggyBank />} title="No expenses in this period" />
        ) : (
          <CategoryBars items={spending.data.items} limit={10} />
        )}
      </CardBody>
      {spending.data && spending.data.total > 10 ? (
        <Pagination page={page} pageSize={10} total={spending.data.total} onPage={setPage} />
      ) : null}
    </Card>
  );
}

function BudgetSection({ month, currency }: { month: string; currency: string }) {
  const budgets = useBudgets({ month, currency, page_size: 100 });
  const { categoryName } = useLookups();
  const items = budgets.data?.items ?? [];
  return (
    <Card>
      <CardHeader title="Budget performance" description={`${formatMonth(month)}, ${currency}`} />
      <CardBody>
        {budgets.isPending ? (
          <Skeleton className="h-40" />
        ) : budgets.isError ? (
          <ErrorState error={budgets.error} onRetry={() => void budgets.refetch()} />
        ) : items.length === 0 ? (
          <EmptyState icon={<PiggyBank />} title="No budgets for this month and currency" />
        ) : (
          <table className="w-full text-left text-[13px]">
            <thead className="text-fg-muted text-xs">
              <tr>
                <th scope="col" className="pb-2 font-medium">
                  Category
                </th>
                <th scope="col" className="pb-2 text-right font-medium">
                  Spent / limit
                </th>
                <th scope="col" className="hidden pb-2 pl-4 font-medium sm:table-cell">
                  Used
                </th>
              </tr>
            </thead>
            <tbody className="divide-line divide-y">
              {items.map((b) => (
                <tr key={b.id}>
                  <td className="py-2.5 pr-2">
                    <span className="block truncate">{categoryName(b.category_id)}</span>
                    <BudgetStatusBadge status={b.status} />
                  </td>
                  <td className="py-2.5 text-right whitespace-nowrap">
                    <Money amount={b.spent} currency={b.currency} />{" "}
                    <span className="text-fg-subtle">
                      / <Money amount={b.amount} currency={b.currency} />
                    </span>
                  </td>
                  <td className="hidden w-32 py-2.5 pl-4 sm:table-cell">
                    <BudgetBar budget={b} label={`${categoryName(b.category_id)} budget`} />
                    <span className="num text-fg-subtle mt-1 block text-xs">
                      {b.percentage_used}%
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </CardBody>
    </Card>
  );
}

function BalancesSection() {
  const balances = useBalances();
  return (
    <Card>
      <CardHeader
        title="Account balances"
        description="Current balances, including opening balances and transfers"
      />
      <CardBody>
        {balances.isPending ? (
          <Skeleton className="h-40" />
        ) : balances.isError ? (
          <ErrorState error={balances.error} onRetry={() => void balances.refetch()} />
        ) : balances.data.items.length === 0 ? (
          <EmptyState icon={<Wallet />} title="No accounts yet" />
        ) : (
          <table className="w-full text-left text-[13px]">
            <thead className="text-fg-muted text-xs">
              <tr>
                <th scope="col" className="pb-2 font-medium">
                  Account
                </th>
                <th scope="col" className="pb-2 text-right font-medium">
                  Balance
                </th>
              </tr>
            </thead>
            <tbody className="divide-line divide-y">
              {balances.data.items.map((a) => (
                <tr key={a.account_id}>
                  <td className="py-2.5">
                    {a.name}{" "}
                    {a.archived ? <span className="text-fg-subtle text-xs">(archived)</span> : null}
                  </td>
                  <td className="py-2.5 text-right">
                    <Money amount={a.balance} currency={a.currency} />
                  </td>
                </tr>
              ))}
            </tbody>
            <tfoot className="border-line-strong border-t">
              {balances.data.totals.map((t) => (
                <tr key={t.currency}>
                  <th scope="row" className="pt-2.5 font-medium">
                    Total {t.currency}
                  </th>
                  <td className="pt-2.5 text-right font-semibold">
                    <Money amount={t.balance} currency={t.currency} />
                  </td>
                </tr>
              ))}
            </tfoot>
          </table>
        )}
      </CardBody>
    </Card>
  );
}
