import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Month } from "@/lib/api/types";
import { formatMonth, formatMonthShort } from "@/lib/format/dates";
import { formatMoney, toChartNumber } from "@/lib/format/money";

interface Point {
  month: Month;
  income: string;
  expenses: string;
}

const compact = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });

/** Income vs expenses per month for one currency. Values come straight from the API. */
export function TrendChart({
  data,
  currency,
  height = 260,
}: {
  data: Point[];
  currency: string;
  height?: number;
}) {
  const rows = data.map((p) => ({
    month: p.month,
    income: toChartNumber(p.income),
    expenses: toChartNumber(p.expenses),
    raw: p,
  }));
  return (
    <div style={{ height }} role="img" aria-label={`Income and expenses per month in ${currency}`}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} barGap={2} margin={{ top: 8, right: 4, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--line)" />
          <XAxis
            dataKey="month"
            tickFormatter={formatMonthShort}
            tickLine={false}
            axisLine={false}
            tick={{ fill: "var(--fg-subtle)", fontSize: 12 }}
          />
          <YAxis
            width={48}
            tickFormatter={(v: number) => compact.format(v)}
            tickLine={false}
            axisLine={false}
            tick={{ fill: "var(--fg-subtle)", fontSize: 12 }}
          />
          <Tooltip
            cursor={{ fill: "var(--raised)" }}
            content={({ active, payload }) => {
              const row = payload[0]?.payload as (typeof rows)[number] | undefined;
              if (!active || !row) return null;
              return (
                <div className="border-line bg-overlay shadow-pop rounded-md border px-3 py-2 text-xs">
                  <p className="text-fg mb-1 font-medium">{formatMonth(row.month)}</p>
                  <p className="num text-positive">
                    Income {formatMoney(row.raw.income, currency)}
                  </p>
                  <p className="num text-negative">
                    Expenses {formatMoney(row.raw.expenses, currency)}
                  </p>
                </div>
              );
            }}
          />
          <Bar
            dataKey="income"
            name="Income"
            fill="var(--chart-1)"
            radius={[3, 3, 0, 0]}
            maxBarSize={22}
          />
          <Bar
            dataKey="expenses"
            name="Expenses"
            fill="var(--chart-5)"
            radius={[3, 3, 0, 0]}
            maxBarSize={22}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export function TrendLegend() {
  return (
    <div className="text-fg-muted flex items-center gap-4 text-xs">
      <span className="flex items-center gap-1.5">
        <span className="size-2 rounded-full bg-[var(--chart-1)]" aria-hidden /> Income
      </span>
      <span className="flex items-center gap-1.5">
        <span className="size-2 rounded-full bg-[var(--chart-5)]" aria-hidden /> Expenses
      </span>
    </div>
  );
}
