import { ArrowLeft, ArrowLeftRight, ReceiptText } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router";
import { Money } from "@/components/money";
import { EmptyState, ErrorState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useTransactions } from "@/features/transactions/api";
import { useTransfers } from "@/features/transfers/api";
import { ApiError } from "@/lib/api/errors";
import { useUser } from "@/lib/auth/auth-context";
import { formatDate, formatTimestamp } from "@/lib/format/dates";
import { useLookups } from "@/lib/lookups";
import { ACCOUNT_TYPE_LABELS } from "@/lib/utils";
import { AccountActions } from "./account-actions";
import { useAccount } from "./api";

export function AccountDetailPage() {
  const { id } = useParams();
  const user = useUser();
  const navigate = useNavigate();
  const account = useAccount(id);
  const transactions = useTransactions({ account_id: id, page_size: 10, sort: "-date" });
  const transfers = useTransfers({ account_id: id, page_size: 10, sort: "-date" });
  const { accountName, categoryName } = useLookups();

  const back = (
    <Link
      to="/accounts"
      className="text-fg-muted hover:text-fg mb-4 inline-flex items-center gap-1.5 text-[13px]"
    >
      <ArrowLeft className="size-4" /> Accounts
    </Link>
  );

  if (account.isPending) return <Skeleton className="h-64" />;
  if (account.isError) {
    const missing = account.error instanceof ApiError && account.error.status === 404;
    return (
      <>
        {back}
        <Card>
          {missing ? (
            <EmptyState
              icon={<ReceiptText />}
              title="Account not found"
              description="It may have been deleted."
            />
          ) : (
            <ErrorState error={account.error} onRetry={() => void account.refetch()} />
          )}
        </Card>
      </>
    );
  }
  const a = account.data;

  return (
    <>
      {back}
      <div className="mb-6 flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h1 className="font-display flex items-center gap-2 text-[26px] font-semibold">
            <span className="truncate">{a.name}</span>
            {a.archived ? <Badge>Archived</Badge> : null}
          </h1>
          <p className="text-fg-muted mt-1 text-[13px]">
            {ACCOUNT_TYPE_LABELS[a.type]} account in {a.currency}
          </p>
        </div>
        <AccountActions
          account={a}
          onDeleted={() => void navigate("/accounts", { replace: true })}
        />
      </div>

      <Card className="divide-line mb-4 grid divide-y sm:grid-cols-3 sm:divide-x sm:divide-y-0">
        <div className="p-5">
          <p className="text-fg-muted text-[13px]">Current balance</p>
          <p className="font-display mt-1.5 text-3xl font-semibold">
            <Money amount={a.balance} currency={a.currency} />
          </p>
        </div>
        <div className="p-5">
          <p className="text-fg-muted text-[13px]">Opening balance</p>
          <p className="mt-1.5 text-lg font-medium">
            <Money amount={a.opening_balance} currency={a.currency} />
          </p>
        </div>
        <div className="p-5">
          <p className="text-fg-muted text-[13px]">Created</p>
          <p className="mt-1.5 text-[13.5px]">{formatTimestamp(a.created_at, user.time_zone)}</p>
          {a.archived_at ? (
            <p className="text-fg-subtle mt-1 text-xs">
              Archived {formatTimestamp(a.archived_at, user.time_zone)}
            </p>
          ) : null}
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader
            title="Latest transactions"
            action={
              <Button asChild variant="ghost" size="sm">
                <Link to={`/transactions?account=${a.id}`}>View all</Link>
              </Button>
            }
          />
          <CardBody className="px-2">
            {transactions.isPending ? (
              <Skeleton className="mx-3 h-32" />
            ) : transactions.isError ? (
              <ErrorState error={transactions.error} onRetry={() => void transactions.refetch()} />
            ) : transactions.data.items.length === 0 ? (
              <EmptyState icon={<ReceiptText />} title="No transactions in this account" />
            ) : (
              <ul className="divide-line divide-y">
                {transactions.data.items.map((t) => (
                  <li key={t.id} className="flex items-center justify-between gap-3 px-3 py-2.5">
                    <div className="min-w-0">
                      <p className="truncate text-[13.5px]">
                        {t.description || categoryName(t.category_id)}
                      </p>
                      <p className="text-fg-subtle text-xs">{formatDate(t.date)}</p>
                    </div>
                    <Money
                      amount={t.amount}
                      currency={t.currency}
                      tone="flow"
                      sign="always"
                      negate={t.type === "expense"}
                    />
                  </li>
                ))}
              </ul>
            )}
          </CardBody>
        </Card>
        <Card>
          <CardHeader
            title="Latest transfers"
            action={
              <Button asChild variant="ghost" size="sm">
                <Link to="/transfers">View all</Link>
              </Button>
            }
          />
          <CardBody className="px-2">
            {transfers.isPending ? (
              <Skeleton className="mx-3 h-32" />
            ) : transfers.isError ? (
              <ErrorState error={transfers.error} onRetry={() => void transfers.refetch()} />
            ) : transfers.data.items.length === 0 ? (
              <EmptyState icon={<ArrowLeftRight />} title="No transfers in or out" />
            ) : (
              <ul className="divide-line divide-y">
                {transfers.data.items.map((t) => {
                  const outgoing = t.from_account_id === a.id;
                  return (
                    <li key={t.id} className="flex items-center justify-between gap-3 px-3 py-2.5">
                      <div className="min-w-0">
                        <p className="truncate text-[13.5px]">
                          {outgoing
                            ? `To ${accountName(t.to_account_id)}`
                            : `From ${accountName(t.from_account_id)}`}
                        </p>
                        <p className="text-fg-subtle text-xs">{formatDate(t.date)}</p>
                      </div>
                      <Money
                        amount={t.amount}
                        currency={t.currency}
                        sign="always"
                        negate={outgoing}
                      />
                    </li>
                  );
                })}
              </ul>
            )}
          </CardBody>
        </Card>
      </div>
    </>
  );
}
