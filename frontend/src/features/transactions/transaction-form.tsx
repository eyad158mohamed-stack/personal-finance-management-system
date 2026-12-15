import { zodResolver } from "@hookform/resolvers/zod";
import { Controller, useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { LookupsGate } from "@/components/lookups-gate";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Select, Textarea } from "@/components/ui/input";
import { Segmented } from "@/components/ui/segmented";
import type { Transaction, TransactionType, TransactionUpdate } from "@/lib/api/types";
import { useUser } from "@/lib/auth/auth-context";
import { isValidIsoDate, todayIn } from "@/lib/format/dates";
import { normalizeMoneyInput } from "@/lib/format/money";
import { showFormError } from "@/lib/forms";
import { useLookups } from "@/lib/lookups";
import { useTransactionMutations } from "./api";

function makeSchema(today: string) {
  return z.object({
    type: z.enum(["income", "expense"]),
    amount: z
      .string()
      .min(1, "Enter an amount.")
      .refine(
        (v) => normalizeMoneyInput(v) !== null,
        "Use a positive number with up to 2 decimals.",
      )
      .refine((v) => Number(normalizeMoneyInput(v) ?? 0) > 0, "The amount must be greater than 0."),
    account_id: z.string().min(1, "Choose an account."),
    category_id: z.string().min(1, "Choose a category."),
    date: z
      .string()
      .refine(isValidIsoDate, "Enter a valid date.")
      .refine((d) => d <= today, "The date can't be in the future."),
    description: z.string().max(255, "Use at most 255 characters."),
    notes: z.string().max(2000, "Use at most 2000 characters."),
  });
}
type Values = z.infer<ReturnType<typeof makeSchema>>;
const FIELDS = [
  "type",
  "amount",
  "account_id",
  "category_id",
  "date",
  "description",
  "notes",
] as const;

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  transaction?: Transaction | undefined;
  initialType?: TransactionType;
  initialAccountId?: string | undefined;
}

export function TransactionFormDialog({
  open,
  onOpenChange,
  transaction,
  initialType = "expense",
  initialAccountId,
}: Props) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title={transaction ? "Edit transaction" : "New transaction"}>
        {open ? (
          <LookupsGate>
            <TransactionForm
              transaction={transaction}
              initialType={initialType}
              initialAccountId={initialAccountId}
              onDone={() => onOpenChange(false)}
            />
          </LookupsGate>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}

function TransactionForm({
  transaction,
  initialType,
  initialAccountId,
  onDone,
}: {
  transaction?: Transaction | undefined;
  initialType: TransactionType;
  initialAccountId?: string | undefined;
  onDone: () => void;
}) {
  const user = useUser();
  const today = todayIn(user.time_zone);
  const { accounts, categories, accountById } = useLookups();
  const { create, update } = useTransactionMutations();
  const activeAccounts = accounts.filter((a) => !a.archived || a.id === transaction?.account_id);
  const firstAccount = initialAccountId ?? activeAccounts[0]?.id ?? "";

  const { register, handleSubmit, formState, setError, control, setValue } = useForm<Values>({
    resolver: zodResolver(makeSchema(today)),
    defaultValues: {
      type: transaction?.type ?? initialType,
      amount: transaction?.amount ?? "",
      account_id: transaction?.account_id ?? firstAccount,
      category_id: transaction?.category_id ?? "",
      date: transaction?.date ?? today,
      description: transaction?.description ?? "",
      notes: transaction?.notes ?? "",
    },
  });
  const type = useWatch({ control, name: "type" });
  const accountId = useWatch({ control, name: "account_id" });
  const currency = accountById.get(accountId)?.currency;
  const typeCategories = categories
    .filter((c) => c.type === type)
    .sort((a, b) => Number(b.is_system) - Number(a.is_system) || a.name.localeCompare(b.name));

  const onSubmit = handleSubmit(async (v) => {
    const values = {
      type: v.type,
      amount: normalizeMoneyInput(v.amount) ?? v.amount,
      account_id: v.account_id,
      category_id: v.category_id,
      date: v.date,
      description: v.description.trim() || null,
      notes: v.notes.trim() || null,
    };
    try {
      if (transaction) {
        // PATCH only what changed (ADR-0027); null clears description/notes.
        const body: TransactionUpdate = {};
        for (const key of Object.keys(values) as (keyof typeof values)[]) {
          if (values[key] !== (transaction[key] ?? null))
            Object.assign(body, { [key]: values[key] });
        }
        if (Object.keys(body).length) await update.mutateAsync({ id: transaction.id, body });
        toast.success("Transaction saved.");
      } else {
        await create.mutateAsync(values);
        toast.success(v.type === "income" ? "Income recorded." : "Expense recorded.");
      }
      onDone();
    } catch (err) {
      showFormError(err, setError, FIELDS);
    }
  });

  if (activeAccounts.length === 0) {
    return (
      <p className="text-fg-muted text-[13px]">
        Add an account first: every transaction belongs to one.
      </p>
    );
  }

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <Controller
        control={control}
        name="type"
        render={({ field }) => (
          <Segmented
            label="Transaction type"
            value={field.value}
            onChange={(t) => {
              field.onChange(t);
              setValue("category_id", "");
            }}
            options={[
              { value: "expense", label: "Expense" },
              { value: "income", label: "Income" },
            ]}
            className="self-start"
          />
        )}
      />
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={currency ? `Amount (${currency})` : "Amount"}
          error={formState.errors.amount?.message}
        >
          <Input
            inputMode="decimal"
            placeholder="0.00"
            autoFocus
            className="num"
            {...register("amount")}
          />
        </Field>
        <Field label="Date" error={formState.errors.date?.message}>
          <Input type="date" max={today} {...register("date")} />
        </Field>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Account" error={formState.errors.account_id?.message}>
          <Select {...register("account_id")}>
            {activeAccounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name} ({a.currency}){a.archived ? " · archived" : ""}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Category" error={formState.errors.category_id?.message}>
          <Select {...register("category_id")}>
            <option value="">Choose…</option>
            {typeCategories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <Field label="Description" error={formState.errors.description?.message}>
        <Input placeholder="e.g. Groceries at the market" {...register("description")} />
      </Field>
      <Field label="Notes" error={formState.errors.notes?.message}>
        <Textarea rows={2} {...register("notes")} />
      </Field>
      <div className="mt-1 flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" loading={formState.isSubmitting}>
          {transaction
            ? "Save transaction"
            : type === "income"
              ? "Record income"
              : "Record expense"}
        </Button>
      </div>
    </form>
  );
}
