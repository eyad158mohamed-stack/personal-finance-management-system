import { ArrowDownLeft, ArrowUpRight, PiggyBank, ReceiptText, Wallet } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router";
import { BudgetBar, BudgetStatusBadge } from "@/components/budget-progress";
import { CategoryBars } from "@/components/charts/category-bars";
import { TrendChart, TrendLegend } from "@/components/charts/trend-chart";
import { Money } from "@/components/money";
import { PageHeader } from "@/components/page-header";
import { EmptyState, ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Segmented } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";
import { useDashboard, useMonthlyTrend, useSpendingByCategory } from "@/features/reports/api";
import { useTransactions } from "@/features/transactions/api";
import type { Dashboard } from "@/lib/api/types";
import { useUser } from "@/lib/auth/auth-context";
import { formatDate, formatMonth, monthRange } from "@/lib/format/dates";
import { orderCurrencies, useLookups } from "@/lib/lookups";
import { ACCOUNT_TYPE_LABELS } from "@/lib/utils";

export function DashboardPage() {
  const user = useUser();
  const dashboard = useDashboard();
  const data = dashboard.data;

  const currencies = useMemo(
    () =>
      data
        ? orderCurrencies(
            [
              ...data.account_balances.totals.map((t) => t.currency),
              ...data.month_summary.currencies.map((c) => c.currency),
            ],
            user.default_currency,
          )
        : [],
    [data, user.default_currency],
  );
  const [picked, setPicked] = useState<string | null>(null);
  const currency =
    picked && currencies.includes(picked) ? picked : (currencies[0] ?? user.default_currency);

  if (dashboard.isPending) return <DashboardSkeleton />;
  if (dashboard.isError)
    return <ErrorState error={dashboard.error} onRetry={() => void dashboard.refetch()} />;
  const d = data as Dashboard;

  if (d.account_balances.total === 0) {
    return (
      <>
        <PageHeader
          title={`Hello, ${user.full_name.split(" ")[0] ?? ""}`}
          description="Your money at a glance."
        />
        <Card>
          <EmptyState
            icon={<Wallet />}
            title="Add your first account to get started"
            description="Accounts hold your balances. Once you have one, record income and expenses against it and this page fills in."
            action={
              <Button asChild>
                <Link to="/accounts?new=1">Add an account</Link>
              </Button>
            }
          />
        </Card>
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="Overview"
        description={`${formatMonth(d.month)} so far, in your time zone (${user.time_zone}).`}
        actions={
          currencies.length > 1 ? (
            <Segmented
              label="Currency"
              value={currency}
              onChange={setPicked}
              options={currencies.map((c) => ({ value: c, label: c }))}
            />
          ) : null
        }
      />
      <Headline data={d} currency={currency} />
      <div className="mt-4 grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <TrendCard currency={currency} />
        <SpendingCard month={d.month} currency={currency} />
        <BudgetsCard data={d} currency={currency} />
        <AccountsCard data={d} currency={currency} />
      </div>
      <RecentTransactions className="mt-4" />
    </>
  );
}

/** Balance (stock) and this month's flow side by side, clearly labelled as different things. */
function Headline({ data, currency }: { data: Dashboard; currency: string }) {
  const balance = data.account_balances.totals.find((t) => t.currency === currency);
  const month = data.month_summary.currencies.find((c) => c.currency === currency);
  const flows = [
    {
      label: "Income",
      icon: ArrowDownLeft,
      value: month?.income ?? "0.00",
      className: "text-positive",
    },
    {
      label: "Expenses",
      icon: ArrowUpRight,
      value: month?.expenses ?? "0.00",
      className: "text-negative",
    },
  ];
  return (
    <Card className="grid overflow-hidden lg:grid-cols-[minmax(0,1.1fr)_minmax(0,2fr)]">
      <div className="border-line border-b p-5 md:p-6 lg:border-r lg:border-b-0">
        <p className="text-fg-muted text-[13px]">Total balance in {currency}</p>
        <p className="font-display mt-2 text-[34px] leading-none font-semibold tracking-[-0.02em] sm:text-[40px]">
          <Money amount={balance?.balance ?? "0.00"} currency={currency} />
        </p>
        <p className="text-fg-subtle mt-3 text-xs">
          Across all {currency} accounts, including opening balances and transfers.
        </p>
      </div>
      <dl className="divide-line grid divide-y sm:grid-cols-3 sm:divide-x sm:divide-y-0">
        {flows.map((f) => (
          <div
            key={f.label}
            className="flex items-baseline justify-between gap-3 px-5 py-3.5 sm:block sm:p-5 md:p-6"
          >
            <dt className="text-fg-muted flex items-center gap-1.5 text-[13px]">
              <f.icon className={`size-3.5 ${f.className}`} aria-hidden /> {f.label}
            </dt>
            <dd className="font-semibold sm:mt-2 sm:text-lg lg:text-xl">
              <Money amount={f.value} currency={currency} />
            </dd>
          </div>
        ))}
        <div className="flex items-baseline justify-between gap-3 px-5 py-3.5 sm:block sm:p-5 md:p-6">
          <dt className="text-fg-muted text-[13px]">Net this month</dt>
          <dd className="font-semibold sm:mt-2 sm:text-lg lg:text-xl">
            <Money amount={month?.net ?? "0.00"} currency={currency} tone="flow" sign="always" />
          </dd>
        </div>
      </dl>
    </Card>
  );
}

function TrendCard({ currency }: { currency: string }) {
  const trend = useMonthlyTrend(6, currency);
  const series = trend.data?.currencies.find((c) => c.currency === currency)?.months ?? [];
  return (
    <Card>
      <CardHeader
        title="Cash flow"
        description="Income and expenses over the last six months"
        action={<TrendLegend />}
      />
      <CardBody>
        {trend.isPending ? (
          <Skeleton className="h-[240px]" />
        ) : trend.isError ? (
          <ErrorState error={trend.error} onRetry={() => void trend.refetch()} />
        ) : series.length === 0 ? (
          <EmptyState
            icon={<ReceiptText />}
            title="No income or expenses yet"
            description={`Transactions in ${currency} will appear here by month.`}
          />
        ) : (
          <TrendChart data={series} currency={currency} height={240} />
        )}
      </CardBody>
    </Card>
  );
}

function SpendingCard({ month, currency }: { month: string; currency: string }) {
  const { from, to } = monthRange(month);
  const spending = useSpendingByCategory({ date_from: from, date_to: to, currency });
  const items = spending.data?.items ?? [];
  return (
    <Card>
      <CardHeader
        title="Spending by category"
        description={formatMonth(month)}
        action={
          <Button asChild variant="ghost" size="sm">
            <Link to="/reports">Reports</Link>
          </Button>
        }
      />
      <CardBody>
        {spending.isPending ? (
          <Skeleton className="h-48" />
        ) : spending.isError ? (
          <ErrorState error={spending.error} onRetry={() => void spending.refetch()} />
        ) : items.length === 0 ? (
          <EmptyState
            icon={<PiggyBank />}
            title="No spending this month"
            description="Expenses you record will be grouped by category here."
          />
        ) : (
          <CategoryBars items={items} />
        )}
      </CardBody>
    </Card>
  );
}

function BudgetsCard({ data, currency }: { data: Dashboard; currency: string }) {
  const { categoryName } = useLookups();
  const items = data.budget_status.items.filter((b) => b.currency === currency);
  return (
    <Card>
      <CardHeader
        title="Budgets"
        description={formatMonth(data.month)}
        action={
          <Button asChild variant="ghost" size="sm">
            <Link to="/budgets">Manage</Link>
          </Button>
        }
      />
      <CardBody>
        {items.length === 0 ? (
          <EmptyState
            icon={<PiggyBank />}
            title={`No ${currency} budgets this month`}
            description="Set a monthly limit for a spending category to track it here."
            action={
              <Button asChild variant="secondary" size="sm">
                <Link to="/budgets?new=1">Create a budget</Link>
              </Button>
            }
          />
        ) : (
          <ul className="flex flex-col gap-4">
            {items.slice(0, 5).map((b) => (
              <li key={b.id}>
                <div className="mb-1.5 flex items-center justify-between gap-2 text-[13px]">
                  <span className="truncate">{categoryName(b.category_id)}</span>
                  <BudgetStatusBadge status={b.status} />
                </div>
                <BudgetBar budget={b} label={`${categoryName(b.category_id)} budget`} />
                <p className="num text-fg-muted mt-1.5 text-xs">
                  <Money amount={b.spent} currency={b.currency} /> of{" "}
                  <Money amount={b.amount} currency={b.currency} />
                </p>
              </li>
            ))}
          </ul>
        )}
      </CardBody>
    </Card>
  );
}

function AccountsCard({ data, currency }: { data: Dashboard; currency: string }) {
  const { accountById } = useLookups();
  const items = data.account_balances.items.filter((a) => a.currency === currency && !a.archived);
  return (
    <Card>
      <CardHeader
        title="Accounts"
        description={`Current balances in ${currency}`}
        action={
          <Button asChild variant="ghost" size="sm">
            <Link to="/accounts">All accounts</Link>
          </Button>
        }
      />
      <CardBody className="px-2">
        {items.length === 0 ? (
          <EmptyState icon={<Wallet />} title={`No active ${currency} accounts`} />
        ) : (
          <ul>
            {items.map((a) => {
              const type = accountById.get(a.account_id)?.type;
              return (
                <li key={a.account_id}>
                  <Link
                    to={`/accounts/${a.account_id}`}
                    className="hover:bg-raised flex items-center justify-between gap-3 rounded-md px-3 py-2.5"
                  >
                    <span className="min-w-0">
                      <span className="block truncate text-[13.5px]">{a.name}</span>
                      {type ? (
                        <span className="text-fg-subtle text-xs">{ACCOUNT_TYPE_LABELS[type]}</span>
                      ) : null}
                    </span>
                    <Money
                      amount={a.balance}
                      currency={a.currency}
                      className="text-[13.5px] font-medium"
                    />
                  </Link>
                </li>
              );
            })}
          </ul>
        )}
      </CardBody>
    </Card>
  );
}

function RecentTransactions({ className }: { className?: string }) {
  const recent = useTransactions({ page: 1, page_size: 6, sort: "-date" });
  const { accountName, categoryName } = useLookups();
  const items = recent.data?.items ?? [];
  return (
    <Card className={className}>
      <CardHeader
        title="Recent transactions"
        action={
          <Button asChild variant="ghost" size="sm">
            <Link to="/transactions">View all</Link>
          </Button>
        }
      />
      <CardBody className="px-2">
        {recent.isPending ? (
          <Skeleton className="mx-3 h-40" />
        ) : recent.isError ? (
          <ErrorState error={recent.error} onRetry={() => void recent.refetch()} />
        ) : items.length === 0 ? (
          <EmptyState
            icon={<ReceiptText />}
            title="No transactions yet"
            action={
              <Button asChild variant="secondary" size="sm">
                <Link to="/transactions?new=expense">Record an expense</Link>
              </Button>
            }
          />
        ) : (
          <ul className="divide-line divide-y">
            {items.map((t) => (
              <li key={t.id} className="flex items-center justify-between gap-3 px-3 py-2.5">
                <div className="min-w-0">
                  <p className="truncate text-[13.5px]">
                    {t.description || categoryName(t.category_id)}
                  </p>
                  <p className="text-fg-subtle truncate text-xs">
                    {formatDate(t.date)} · {accountName(t.account_id)}
                  </p>
                </div>
                <Money
                  amount={t.amount}
                  currency={t.currency}
                  tone="flow"
                  sign="always"
                  negate={t.type === "expense"}
                  className="text-[13.5px] font-medium"
                />
              </li>
            ))}
          </ul>
        )}
      </CardBody>
    </Card>
  );
}

function DashboardSkeleton() {
  return (
    <div role="status" aria-label="Loading overview">
      <Skeleton className="h-8 w-40" />
      <Skeleton className="mt-2 h-4 w-64" />
      <Skeleton className="mt-6 h-36" />
      <div className="mt-4 grid gap-4 lg:grid-cols-[3fr_2fr]">
        <Skeleton className="h-80" />
        <Skeleton className="h-80" />
      </div>
    </div>
  );
}
