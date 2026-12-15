import { ArrowLeftRight, ArrowRight, MoreHorizontal, Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { Money } from "@/components/money";
import { PageHeader } from "@/components/page-header";
import { Pagination } from "@/components/pagination";
import { EmptyState, ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown";
import { Input, Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { errorMessage } from "@/lib/api/errors";
import type { Transfer, TransferQuery } from "@/lib/api/types";
import { formatDate } from "@/lib/format/dates";
import { useLookups } from "@/lib/lookups";
import { useNewParam } from "@/lib/use-new-param";
import { useTransferMutations, useTransfers } from "./api";
import { TransferFormDialog } from "./transfer-form";

export function TransfersPage() {
  const [newParam, clearNew] = useNewParam();
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<Transfer | null>(null);
  const [deleting, setDeleting] = useState<Transfer | null>(null);
  const [filters, setFilters] = useState<TransferQuery>({ sort: "-date" });
  const [page, setPage] = useState(1);
  const list = useTransfers({ ...filters, page, page_size: 20 });
  const { accounts, accountName } = useLookups();
  const { remove } = useTransferMutations();

  const set = (patch: Partial<TransferQuery>) => {
    setFilters((f) => ({ ...f, ...patch }));
    setPage(1);
  };

  const doDelete = async () => {
    if (!deleting) return;
    try {
      await remove.mutateAsync(deleting.id);
      toast.success("Transfer deleted. Both balances were restored.");
    } catch (err) {
      toast.error(errorMessage(err));
    }
    setDeleting(null);
  };

  const actions = (t: Transfer) => (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon-sm" aria-label="Transfer actions">
          <MoreHorizontal />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent>
        <DropdownMenuItem onSelect={() => setEditing(t)}>
          <Pencil /> Edit
        </DropdownMenuItem>
        <DropdownMenuItem danger onSelect={() => setDeleting(t)}>
          <Trash2 /> Delete
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );

  return (
    <>
      <PageHeader
        title="Transfers"
        description="Money moved between your own accounts. Transfers change balances but never count as income or spending."
        actions={
          <Button onClick={() => setCreating(true)}>
            <Plus /> New transfer
          </Button>
        }
      />
      <Card className="mb-4 flex flex-wrap items-center gap-2 p-3">
        <Select
          aria-label="Account"
          className="w-auto min-w-48"
          value={filters.account_id ?? ""}
          onChange={(e) => set({ account_id: e.target.value || undefined })}
        >
          <option value="">All accounts</option>
          {accounts.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </Select>
        <label className="text-fg-muted flex items-center gap-2 text-[13px]">
          From
          <Input
            type="date"
            className="w-auto"
            value={filters.date_from ?? ""}
            max={filters.date_to}
            onChange={(e) => set({ date_from: e.target.value || undefined })}
          />
        </label>
        <label className="text-fg-muted flex items-center gap-2 text-[13px]">
          to
          <Input
            type="date"
            className="w-auto"
            value={filters.date_to ?? ""}
            min={filters.date_from}
            onChange={(e) => set({ date_to: e.target.value || undefined })}
          />
        </label>
        <Select
          aria-label="Sort"
          className="w-auto"
          value={filters.sort}
          onChange={(e) => set({ sort: e.target.value as "date" | "-date" })}
        >
          <option value="-date">Newest first</option>
          <option value="date">Oldest first</option>
        </Select>
      </Card>
      <Card>
        {list.isPending ? (
          <div className="space-y-2 p-4">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-12" />
            ))}
          </div>
        ) : list.isError ? (
          <ErrorState error={list.error} onRetry={() => void list.refetch()} />
        ) : list.data.items.length === 0 ? (
          <EmptyState
            icon={<ArrowLeftRight />}
            title="No transfers"
            description="Move money between accounts, for example from checking to savings."
            action={
              <Button onClick={() => setCreating(true)}>
                <Plus /> New transfer
              </Button>
            }
          />
        ) : (
          <>
            <ul className="divide-line divide-y">
              {list.data.items.map((t) => (
                <li key={t.id} className="flex items-center gap-3 py-2 pr-3 pl-4 sm:pl-5">
                  <div className="min-w-0 flex-1 py-1">
                    <p className="flex flex-wrap items-center gap-1.5 text-[13.5px]">
                      <span className="truncate">{accountName(t.from_account_id)}</span>
                      <ArrowRight className="text-fg-subtle size-3.5 shrink-0" aria-label="to" />
                      <span className="truncate">{accountName(t.to_account_id)}</span>
                    </p>
                    <p className="text-fg-subtle truncate text-xs">
                      {formatDate(t.date)}
                      {t.description ? ` · ${t.description}` : ""}
                    </p>
                  </div>
                  <Money amount={t.amount} currency={t.currency} className="font-medium" />
                  {actions(t)}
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
      <TransferFormDialog
        open={creating || newParam !== null}
        onOpenChange={(o) => {
          setCreating(o);
          if (!o) clearNew();
        }}
      />
      <TransferFormDialog
        open={!!editing}
        transfer={editing ?? undefined}
        onOpenChange={(o) => !o && setEditing(null)}
      />
      <ConfirmDialog
        open={!!deleting}
        onOpenChange={(o) => !o && setDeleting(null)}
        title="Delete this transfer?"
        description="Both account balances go back to how they were before it. This can't be undone."
        confirmLabel="Delete transfer"
        pending={remove.isPending}
        onConfirm={() => void doDelete()}
      />
    </>
  );
}
