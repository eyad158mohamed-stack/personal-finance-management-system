import { ListFilter, Pencil, Plus, ReceiptText, Search, Trash2, X } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { Money } from "@/components/money";
import { PageHeader } from "@/components/page-header";
import { Pagination } from "@/components/pagination";
import { EmptyState, ErrorState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Input, Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "@/lib/api/errors";
import type {
  Transaction,
  TransactionQuery,
  TransactionSort,
  TransactionType,
} from "@/lib/api/types";
import { useUser } from "@/lib/auth/auth-context";
import { formatDate, formatTimestamp } from "@/lib/format/dates";
import { useLookups } from "@/lib/lookups";
import { useDebounced } from "@/lib/use-debounced";
import { useNewParam } from "@/lib/use-new-param";
import { cn } from "@/lib/utils";
import { useTransactionMutations, useTransactions } from "./api";
import { TransactionFormDialog } from "./transaction-form";

const PAGE_SIZE = 20;

export function TransactionsPage() {
  const [params] = useSearchParams();
  const [newParam, clearNew] = useNewParam();
  const [creating, setCreating] = useState<TransactionType | null>(null);
  const [editing, setEditing] = useState<Transaction | null>(null);
  const [viewing, setViewing] = useState<Transaction | null>(null);
  const [deleting, setDeleting] = useState<Transaction | null>(null);

  const [search, setSearch] = useState("");
  const [filters, setFilters] = useState<Omit<TransactionQuery, "q" | "page" | "page_size">>(
    () => ({
      sort: "-date",
      account_id: params.get("account") ?? undefined,
    }),
  );
  const [page, setPage] = useState(1);
  const [showFilters, setShowFilters] = useState(false);
  const q = useDebounced(search.trim());
  const query: TransactionQuery = { ...filters, q: q || undefined, page, page_size: PAGE_SIZE };
  const list = useTransactions(query);
  const { accounts, categories, accountName, categoryName } = useLookups();
  const { remove } = useTransactionMutations();

  const setFilter = <K extends keyof typeof filters>(key: K, value: (typeof filters)[K]) => {
    setFilters((f) => ({ ...f, [key]: value || undefined }));
    setPage(1);
  };
  const filtered = !!(
    q ||
    filters.account_id ||
    filters.category_id ||
    filters.type ||
    filters.date_from ||
    filters.date_to
  );
  const newType: TransactionType | null =
    creating ?? (newParam === "income" ? "income" : newParam ? "expense" : null);

  const doDelete = async () => {
    if (!deleting) return;
    try {
      await remove.mutateAsync(deleting.id);
      toast.success("Transaction deleted.");
      setViewing(null);
    } catch (err) {
      toast.error(errorMessage(err));
    }
    setDeleting(null);
  };

  return (
    <>
      <PageHeader
        title="Transactions"
        description="Income and expenses. Transfers between your accounts are listed separately."
        actions={
          <>
            <Button variant="secondary" onClick={() => setCreating("income")}>
              <Plus /> Income
            </Button>
            <Button onClick={() => setCreating("expense")}>
              <Plus /> Expense
            </Button>
          </>
        }
      />

      <Button
        variant="secondary"
        className="mb-3 sm:hidden"
        aria-expanded={showFilters}
        aria-controls="transaction-filters"
        onClick={() => setShowFilters((v) => !v)}
      >
        <ListFilter />{" "}
        {showFilters ? "Hide filters" : filtered ? "Filters (on)" : "Search and filter"}
      </Button>
      <Card id="transaction-filters" className={cn("mb-4 p-3", !showFilters && "max-sm:hidden")}>
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-[minmax(0,2fr)_repeat(3,minmax(0,1fr))]">
          <label className="relative">
            <span className="sr-only">Search descriptions and notes</span>
            <Search
              className="text-fg-subtle pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2"
              aria-hidden
            />
            <Input
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search descriptions and notes"
              className="pl-9"
              maxLength={255}
            />
          </label>
          <Select
            aria-label="Type"
            value={filters.type ?? ""}
            onChange={(e) => setFilter("type", e.target.value as TransactionType)}
          >
            <option value="">Income and expenses</option>
            <option value="income">Income only</option>
            <option value="expense">Expenses only</option>
          </Select>
          <Select
            aria-label="Account"
            value={filters.account_id ?? ""}
            onChange={(e) => setFilter("account_id", e.target.value)}
          >
            <option value="">All accounts</option>
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </Select>
          <Select
            aria-label="Category"
            value={filters.category_id ?? ""}
            onChange={(e) => setFilter("category_id", e.target.value)}
          >
            <option value="">All categories</option>
            {categories
              .filter((c) => !filters.type || c.type === filters.type)
              .map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
          </Select>
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <label className="text-fg-muted flex items-center gap-2 text-[13px]">
            From
            <Input
              type="date"
              className="w-auto"
              value={filters.date_from ?? ""}
              max={filters.date_to}
              onChange={(e) => setFilter("date_from", e.target.value)}
            />
          </label>
          <label className="text-fg-muted flex items-center gap-2 text-[13px]">
            to
            <Input
              type="date"
              className="w-auto"
              value={filters.date_to ?? ""}
              min={filters.date_from}
              onChange={(e) => setFilter("date_to", e.target.value)}
            />
          </label>
          <Select
            aria-label="Sort"
            className="w-auto"
            value={filters.sort}
            onChange={(e) => setFilter("sort", e.target.value as TransactionSort)}
          >
            <option value="-date">Newest first</option>
            <option value="date">Oldest first</option>
            <option value="-amount">Largest amount</option>
            <option value="amount">Smallest amount</option>
          </Select>
          {filtered ? (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setSearch("");
                setFilters({ sort: filters.sort });
                setPage(1);
              }}
            >
              <X /> Clear filters
            </Button>
          ) : null}
        </div>
      </Card>

      <Card
        className={cn(list.isFetching && !list.isPending && "opacity-80 transition-opacity")}
        aria-busy={list.isFetching}
      >
        {list.isPending ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 6 }, (_, i) => (
              <Skeleton key={i} className="h-12" />
            ))}
          </div>
        ) : list.isError ? (
          <ErrorState error={list.error} onRetry={() => void list.refetch()} />
        ) : list.data.items.length === 0 ? (
          <EmptyState
            icon={<ReceiptText />}
            title={filtered ? "No transactions match these filters" : "No transactions yet"}
            description={
              filtered
                ? "Try a wider date range or clear the filters."
                : "Record income and expenses to see them here."
            }
            action={
              filtered ? undefined : (
                <Button onClick={() => setCreating("expense")}>
                  <Plus /> Record an expense
                </Button>
              )
            }
          />
        ) : (
          <>
            <table className="hidden w-full text-left text-[13.5px] md:table">
              <caption className="sr-only">Transactions</caption>
              <thead className="border-line text-fg-muted border-b text-xs">
                <tr>
                  <th scope="col" className="px-5 py-3 font-medium">
                    Date
                  </th>
                  <th scope="col" className="px-3 py-3 font-medium">
                    Description
                  </th>
                  <th scope="col" className="px-3 py-3 font-medium">
                    Category
                  </th>
                  <th scope="col" className="px-3 py-3 font-medium">
                    Account
                  </th>
                  <th scope="col" className="px-5 py-3 text-right font-medium">
                    Amount
                  </th>
                </tr>
              </thead>
              <tbody className="divide-line divide-y">
                {list.data.items.map((t) => (
                  <tr
                    key={t.id}
                    className="hover:bg-raised/50 cursor-pointer"
                    onClick={() => setViewing(t)}
                  >
                    <td className="num text-fg-muted px-5 py-3 whitespace-nowrap">
                      {formatDate(t.date)}
                    </td>
                    <td className="max-w-72 px-3 py-3">
                      <button
                        className="hover:text-accent max-w-full cursor-pointer truncate text-left"
                        onClick={() => setViewing(t)}
                      >
                        {t.description || <span className="text-fg-subtle">No description</span>}
                      </button>
                    </td>
                    <td className="text-fg-muted px-3 py-3">{categoryName(t.category_id)}</td>
                    <td className="text-fg-muted px-3 py-3">{accountName(t.account_id)}</td>
                    <td className="px-5 py-3 text-right font-medium">
                      <Money
                        amount={t.amount}
                        currency={t.currency}
                        tone="flow"
                        sign="always"
                        negate={t.type === "expense"}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <ul className="divide-line divide-y md:hidden">
              {list.data.items.map((t) => (
                <li key={t.id}>
                  <button
                    className="flex w-full cursor-pointer items-center justify-between gap-3 px-4 py-3 text-left"
                    onClick={() => setViewing(t)}
                  >
                    <span className="min-w-0">
                      <span className="block truncate text-[13.5px]">
                        {t.description || categoryName(t.category_id)}
                      </span>
                      <span className="text-fg-subtle block truncate text-xs">
                        {formatDate(t.date)} · {accountName(t.account_id)}
                      </span>
                    </span>
                    <Money
                      amount={t.amount}
                      currency={t.currency}
                      tone="flow"
                      sign="always"
                      negate={t.type === "expense"}
                      className="font-medium"
                    />
                  </button>
                </li>
              ))}
            </ul>
            <Pagination
              page={list.data.page}
              pageSize={list.data.page_size}
              total={list.data.total}
              onPage={setPage}
            />
          </>
        )}
      </Card>

      <TransactionDetails
        transaction={viewing}
        onClose={() => setViewing(null)}
        onEdit={(t) => {
          setViewing(null);
          setEditing(t);
        }}
        onDelete={setDeleting}
      />
      <TransactionFormDialog
        open={newType !== null}
        initialType={newType ?? "expense"}
        initialAccountId={filters.account_id}
        onOpenChange={(o) => {
          if (!o) {
            setCreating(null);
            clearNew();
          }
        }}
      />
      <TransactionFormDialog
        open={!!editing}
        transaction={editing ?? undefined}
        onOpenChange={(o) => !o && setEditing(null)}
      />
      <ConfirmDialog
        open={!!deleting}
        onOpenChange={(o) => !o && setDeleting(null)}
        title="Delete this transaction?"
        description="The account balance, budgets and reports will update. This can't be undone."
        confirmLabel="Delete transaction"
        pending={remove.isPending}
        onConfirm={() => void doDelete()}
      />
    </>
  );
}

function TransactionDetails({
  transaction: t,
  onClose,
  onEdit,
  onDelete,
}: {
  transaction: Transaction | null;
  onClose: () => void;
  onEdit: (t: Transaction) => void;
  onDelete: (t: Transaction) => void;
}) {
  const user = useUser();
  const { accountName, categoryName } = useLookups();
  return (
    <Dialog open={!!t} onOpenChange={(o) => !o && onClose()}>
      {t ? (
        <DialogContent title={t.description || categoryName(t.category_id)}>
          <div className="mb-5">
            <Badge tone={t.type === "income" ? "positive" : "negative"}>
              {t.type === "income" ? "Income" : "Expense"}
            </Badge>
            <p className="font-display mt-2 text-3xl font-semibold">
              <Money
                amount={t.amount}
                currency={t.currency}
                tone="flow"
                sign="always"
                negate={t.type === "expense"}
              />
            </p>
          </div>
          <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2.5 text-[13.5px]">
            <dt className="text-fg-muted">Date</dt>
            <dd>{formatDate(t.date)}</dd>
            <dt className="text-fg-muted">Account</dt>
            <dd>{accountName(t.account_id)}</dd>
            <dt className="text-fg-muted">Category</dt>
            <dd>{categoryName(t.category_id)}</dd>
            {t.notes ? (
              <>
                <dt className="text-fg-muted">Notes</dt>
                <dd className="whitespace-pre-wrap">{t.notes}</dd>
              </>
            ) : null}
            <dt className="text-fg-muted">Last changed</dt>
            <dd className="text-fg-muted">{formatTimestamp(t.updated_at, user.time_zone)}</dd>
          </dl>
          <div className="mt-6 flex justify-between gap-2">
            <Button variant="danger-ghost" onClick={() => onDelete(t)}>
              <Trash2 /> Delete
            </Button>
            <Button variant="secondary" onClick={() => onEdit(t)}>
              <Pencil /> Edit
            </Button>
          </div>
        </DialogContent>
      ) : null}
    </Dialog>
  );
}
