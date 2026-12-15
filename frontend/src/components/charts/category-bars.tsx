import type { CategorySpending } from "@/lib/api/types";
import { formatMoney } from "@/lib/format/money";

const COLORS = [
  "var(--chart-1)",
  "var(--chart-2)",
  "var(--chart-3)",
  "var(--chart-4)",
  "var(--chart-6)",
  "var(--chart-5)",
];

/** Spending share per category as a ranked bar list (easier to read than a pie). */
export function CategoryBars({ items, limit = 6 }: { items: CategorySpending[]; limit?: number }) {
  const shown = items.slice(0, limit);
  const rest = items.length - shown.length;
  return (
    <ul className="flex flex-col gap-3.5">
      {shown.map((item, i) => (
        <li key={`${item.currency}-${item.category_id}`}>
          <div className="mb-1.5 flex items-baseline justify-between gap-3 text-[13px]">
            <span className="text-fg truncate">{item.category_name}</span>
            <span className="num flex shrink-0 gap-3">
              <span className="text-fg">{formatMoney(item.amount, item.currency)}</span>
              <span className="text-fg-subtle w-12 text-right">{item.share}%</span>
            </span>
          </div>
          <div className="bg-raised h-1.5 overflow-hidden rounded-full" aria-hidden>
            <div
              className="h-full rounded-full"
              style={{
                width: `${Math.min(100, Number(item.share))}%`,
                background: COLORS[i % COLORS.length],
              }}
            />
          </div>
        </li>
      ))}
      {rest > 0 ? (
        <li className="text-fg-subtle text-xs">
          and {rest} more categor{rest === 1 ? "y" : "ies"}
        </li>
      ) : null}
    </ul>
  );
}
