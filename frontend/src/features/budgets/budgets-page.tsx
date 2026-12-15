import { Copy, MoreHorizontal, Pencil, PiggyBank, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { BudgetBar, BudgetStatusBadge } from "@/components/budget-progress";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { Money } from "@/components/money";
import { MonthPicker } from "@/components/month-picker";
import { PageHeader } from "@/components/page-header";
import { EmptyState, ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "@/lib/api/errors";
import type { Budget } from "@/lib/api/types";
import { useUser } from "@/lib/auth/auth-context";
import { addMonths, formatMonth, monthOf, todayIn } from "@/lib/format/dates";
import { isNegative } from "@/lib/format/money";
import { useLookups } from "@/lib/lookups";
import { useNewParam } from "@/lib/use-new-param";
import { useBudgetMutations, useBudgets } from "./api";
import { BudgetFormDialog } from "./budget-form";

export function BudgetsPage() {
  const user = useUser();
  const [month, setMonth] = useState(() => monthOf(todayIn(user.time_zone)));
  const [newParam, clearNew] = useNewParam();
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<Budget | null>(null);
  const [deleting, setDeleting] = useState<Budget | null>(null);
  const budgets = useBudgets({ month, page_size: 100 });
  const { categoryName } = useLookups();
  const { remove, copy } = useBudgetMutations();
  const previous = addMonths(month, -1);

  const doCopy = async () => {
    try {
      const r = await copy.mutateAsync({ source_month: previous, target_month: month });
      toast.success(
        r.created === 0
          ? `Nothing to copy: ${formatMonth(previous)} has no new budgets for this month.`
          : `Copied ${r.created} budget${r.created === 1 ? "" : "s"} from ${formatMonth(previous)}${r.skipped ? ` (${r.skipped} already existed)` : ""}.`,
      );
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const doDelete = async () => {
    if (!deleting) return;
    try {
      await remove.mutateAsync(deleting.id);
      toast.success("Budget deleted.");
    } catch (err) {
      toast.error(errorMessage(err));
    }
    setDeleting(null);
  };

  const items = [...(budgets.data?.items ?? [])].sort(
    (a, b) =>
      a.currency.localeCompare(b.currency) || Number(b.percentage_used) - Number(a.percentage_used),
  );

  return (
    <>
      <PageHeader
        title="Budgets"
        description="Monthly limits per spending category. Spent amounts come from your recorded expenses."
        actions={
          <>
            <Button variant="secondary" onClick={() => void doCopy()} loading={copy.isPending}>
              <Copy /> Copy {formatMonth(previous, "short")}
            </Button>
            <Button onClick={() => setCreating(true)}>
              <Plus /> New budget
            </Button>
          </>
        }
      />
      <div className="mb-4">
        <MonthPicker month={month} onChange={setMonth} />
      </div>
      {budgets.isPending ? (
        <div className="grid gap-3 md:grid-cols-2">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-36" />
          ))}
        </div>
      ) : budgets.isError ? (
        <Card>
          <ErrorState error={budgets.error} onRetry={() => void budgets.refetch()} />
        </Card>
      ) : items.length === 0 ? (
        <Card>
          <EmptyState
            icon={<PiggyBank />}
            title={`No budgets for ${formatMonth(month)}`}
            description="Create one, or copy last month's budgets to this month."
            action={
              <Button onClick={() => setCreating(true)}>
                <Plus /> New budget
              </Button>
            }
          />
        </Card>
      ) : (
        <ul className="grid gap-3 md:grid-cols-2">
          {items.map((b) => (
            <li key={b.id}>
              <Card className="p-5">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate font-medium">{categoryName(b.category_id)}</p>
                    <p className="text-fg-subtle mt-0.5 text-xs">{b.currency}</p>
                  </div>
                  <div className="flex items-center gap-1">
                    <BudgetStatusBadge status={b.status} />
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <Button
                          variant="ghost"
                          size="icon-sm"
                          aria-label={`Actions for ${categoryName(b.category_id)} budget`}
                        >
                          <MoreHorizontal />
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent>
                        <DropdownMenuItem onSelect={() => setEditing(b)}>
                          <Pencil /> Edit
                        </DropdownMenuItem>
                        <DropdownMenuItem danger onSelect={() => setDeleting(b)}>
                          <Trash2 /> Delete
                        </DropdownMenuItem>
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </div>
                </div>
                <BudgetBar
                  budget={b}
                  label={`${categoryName(b.category_id)} budget`}
                  className="mt-4"
                />
                <dl className="mt-4 grid grid-cols-3 gap-2 text-[13px]">
                  <div>
                    <dt className="text-fg-muted text-xs">Spent</dt>
                    <dd className="mt-0.5 font-medium">
                      <Money amount={b.spent} currency={b.currency} />
                    </dd>
                  </div>
                  <div>
                    <dt className="text-fg-muted text-xs">Limit</dt>
                    <dd className="mt-0.5">
                      <Money amount={b.amount} currency={b.currency} />
                    </dd>
                  </div>
                  <div className="text-right">
                    <dt className="text-fg-muted text-xs">
                      {isNegative(b.remaining) ? "Over by" : "Left"}
                    </dt>
                    <dd
                      className={
                        isNegative(b.remaining)
                          ? "text-negative mt-0.5 font-medium"
                          : "mt-0.5 font-medium"
                      }
                    >
                      <Money
                        amount={isNegative(b.remaining) ? b.remaining.slice(1) : b.remaining}
                        currency={b.currency}
                      />
                    </dd>
                  </div>
                </dl>
                <p className="num text-fg-subtle mt-3 text-xs">{b.percentage_used}% used</p>
              </Card>
            </li>
          ))}
        </ul>
      )}
      <BudgetFormDialog
        open={creating || newParam !== null}
        month={month}
        onOpenChange={(o) => {
          setCreating(o);
          if (!o) clearNew();
        }}
      />
      <BudgetFormDialog
        open={!!editing}
        budget={editing ?? undefined}
        month={month}
        onOpenChange={(o) => !o && setEditing(null)}
      />
      <ConfirmDialog
        open={!!deleting}
        onOpenChange={(o) => !o && setDeleting(null)}
        title="Delete this budget?"
        description="Your transactions are not affected; only the limit is removed."
        confirmLabel="Delete budget"
        pending={remove.isPending}
        onConfirm={() => void doDelete()}
      />
    </>
  );
}
