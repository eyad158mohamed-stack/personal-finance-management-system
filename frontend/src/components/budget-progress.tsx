import { Badge } from "@/components/ui/badge";
import type { Budget } from "@/lib/api/types";
import { cn } from "@/lib/utils";

export const BUDGET_STATUS = {
  on_track: { label: "On track", tone: "positive", bar: "bg-positive" },
  warning: { label: "Close to limit", tone: "warning", bar: "bg-warning" },
  exceeded: { label: "Over budget", tone: "negative", bar: "bg-negative" },
} as const;

export function BudgetStatusBadge({ status }: { status: Budget["status"] }) {
  const s = BUDGET_STATUS[status];
  return <Badge tone={s.tone}>{s.label}</Badge>;
}

/** Bar uses the backend's percentage_used and status; nothing is recomputed here. */
export function BudgetBar({
  budget,
  label,
  className,
}: {
  budget: Pick<Budget, "percentage_used" | "status">;
  /** Accessible name, e.g. "Groceries budget". */
  label: string;
  className?: string;
}) {
  const pct = Math.max(0, Math.min(100, Number(budget.percentage_used)));
  return (
    <div
      className={cn("bg-raised h-2 overflow-hidden rounded-full", className)}
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(pct)}
      aria-valuetext={`${budget.percentage_used}% used`}
    >
      <div
        className={cn("h-full rounded-full transition-[width]", BUDGET_STATUS[budget.status].bar)}
        style={{ width: `${pct}%` }}
      />
    </div>
  );
}
