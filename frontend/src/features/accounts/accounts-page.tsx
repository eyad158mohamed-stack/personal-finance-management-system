import { Plus, Wallet } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router";
import { Money } from "@/components/money";
import { PageHeader } from "@/components/page-header";
import { EmptyState, ErrorState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Segmented } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";
import { useBalances } from "@/features/reports/api";
import type { Account } from "@/lib/api/types";
import { useNewParam } from "@/lib/use-new-param";
import { ACCOUNT_TYPE_LABELS } from "@/lib/utils";
import { AccountActions } from "./account-actions";
import { AccountFormDialog } from "./account-form";
import { useAccounts } from "./api";

type View = "active" | "archived";

export function AccountsPage() {
  const accounts = useAccounts();
  const balances = useBalances();
  const [newParam, clearNew] = useNewParam();
  const [creating, setCreating] = useState(false);
  const [view, setView] = useState<View>("active");
  const open = creating || newParam !== null;

  const shown = useMemo(
    () =>
      (accounts.data ?? [])
        .filter((a) => a.archived === (view === "archived"))
        .sort((a, b) => a.name.localeCompare(b.name)),
    [accounts.data, view],
  );
  const archivedCount = (accounts.data ?? []).filter((a) => a.archived).length;

  return (
    <>
      <PageHeader
        title="Accounts"
        description="Balances include opening balances and transfers, as calculated by the server."
        actions={
          <Button onClick={() => setCreating(true)}>
            <Plus /> New account
          </Button>
        }
      />

      {balances.data && balances.data.totals.length > 0 ? (
        <div className="mb-5 flex flex-wrap gap-3">
          {balances.data.totals.map((t) => (
            <div
              key={t.currency}
              className="border-line bg-surface min-w-40 rounded-lg border px-4 py-3"
            >
              <p className="text-fg-muted text-xs">Total in {t.currency}</p>
              <p className="mt-1 text-lg font-semibold">
                <Money amount={t.balance} currency={t.currency} />
              </p>
            </div>
          ))}
        </div>
      ) : null}

      {archivedCount > 0 ? (
        <Segmented
          className="mb-4"
          label="Show accounts"
          value={view}
          onChange={setView}
          options={[
            { value: "active", label: "Active" },
            { value: "archived", label: `Archived (${archivedCount})` },
          ]}
        />
      ) : null}

      <Card>
        {accounts.isPending ? (
          <div className="space-y-2 p-4">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-14" />
            ))}
          </div>
        ) : accounts.isError ? (
          <ErrorState error={accounts.error} onRetry={() => void accounts.refetch()} />
        ) : shown.length === 0 ? (
          <EmptyState
            icon={<Wallet />}
            title={view === "archived" ? "No archived accounts" : "No accounts yet"}
            description={
              view === "archived"
                ? undefined
                : "Add the bank accounts, cards and cash you want to track."
            }
            action={
              view === "active" ? (
                <Button onClick={() => setCreating(true)}>
                  <Plus /> Add an account
                </Button>
              ) : undefined
            }
          />
        ) : (
          <AccountTable accounts={shown} />
        )}
      </Card>

      <AccountFormDialog
        open={open}
        onOpenChange={(o) => {
          setCreating(o);
          if (!o) clearNew();
        }}
      />
    </>
  );
}

function AccountTable({ accounts }: { accounts: Account[] }) {
  return (
    <>
      {/* Desktop/tablet table */}
      <table className="hidden w-full text-left text-[13.5px] md:table">
        <caption className="sr-only">Accounts</caption>
        <thead className="border-line text-fg-muted border-b text-xs">
          <tr>
            <th scope="col" className="px-5 py-3 font-medium">
              Account
            </th>
            <th scope="col" className="px-3 py-3 font-medium">
              Type
            </th>
            <th scope="col" className="px-3 py-3 text-right font-medium">
              Opening balance
            </th>
            <th scope="col" className="px-3 py-3 text-right font-medium">
              Current balance
            </th>
            <th scope="col" className="w-12 px-3 py-3">
              <span className="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-line divide-y">
          {accounts.map((a) => (
            <tr key={a.id} className="hover:bg-raised/50">
              <td className="px-5 py-3">
                <Link to={`/accounts/${a.id}`} className="hover:text-accent font-medium">
                  {a.name}
                </Link>
                <span className="text-fg-subtle ml-2 text-xs">{a.currency}</span>
              </td>
              <td className="text-fg-muted px-3 py-3">{ACCOUNT_TYPE_LABELS[a.type]}</td>
              <td className="text-fg-muted px-3 py-3 text-right">
                <Money amount={a.opening_balance} currency={a.currency} />
              </td>
              <td className="px-3 py-3 text-right font-medium">
                <Money amount={a.balance} currency={a.currency} />
              </td>
              <td className="px-3 py-3 text-right">
                <AccountActions account={a} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {/* Mobile list */}
      <ul className="divide-line divide-y md:hidden">
        {accounts.map((a) => (
          <li key={a.id} className="flex items-center gap-2 py-1 pr-2 pl-4">
            <Link
              to={`/accounts/${a.id}`}
              className="flex min-w-0 flex-1 items-center justify-between gap-3 py-2.5"
            >
              <span className="min-w-0">
                <span className="block truncate font-medium">{a.name}</span>
                <span className="text-fg-subtle text-xs">
                  {ACCOUNT_TYPE_LABELS[a.type]} · {a.currency}
                  {a.archived ? <Badge className="ml-2">Archived</Badge> : null}
                </span>
              </span>
              <Money amount={a.balance} currency={a.currency} className="font-medium" />
            </Link>
            <AccountActions account={a} />
          </li>
        ))}
      </ul>
    </>
  );
}
