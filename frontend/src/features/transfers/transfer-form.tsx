import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect } from "react";
import { useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { LookupsGate } from "@/components/lookups-gate";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import type { Transfer, TransferUpdate } from "@/lib/api/types";
import { useUser } from "@/lib/auth/auth-context";
import { isValidIsoDate, todayIn } from "@/lib/format/dates";
import { normalizeMoneyInput } from "@/lib/format/money";
import { showFormError } from "@/lib/forms";
import { useLookups } from "@/lib/lookups";
import { useTransferMutations } from "./api";

function makeSchema(today: string) {
  return z
    .object({
      from_account_id: z.string().min(1, "Choose the account the money leaves."),
      to_account_id: z.string().min(1, "Choose the account the money goes to."),
      amount: z
        .string()
        .min(1, "Enter an amount.")
        .refine(
          (v) => normalizeMoneyInput(v) !== null,
          "Use a positive number with up to 2 decimals.",
        )
        .refine(
          (v) => Number(normalizeMoneyInput(v) ?? 0) > 0,
          "The amount must be greater than 0.",
        ),
      date: z
        .string()
        .refine(isValidIsoDate, "Enter a valid date.")
        .refine((d) => d <= today, "Transfers can't be dated in the future."),
      description: z.string().max(255, "Use at most 255 characters."),
    })
    .refine((v) => v.from_account_id !== v.to_account_id, {
      path: ["to_account_id"],
      error: "Choose two different accounts.",
    });
}
type Values = z.infer<ReturnType<typeof makeSchema>>;

export function TransferFormDialog({
  open,
  onOpenChange,
  transfer,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  transfer?: Transfer | undefined;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        title={transfer ? "Edit transfer" : "New transfer"}
        description={
          transfer
            ? "The accounts of a transfer can't change. Delete it and create a new one instead."
            : "Move money between two of your accounts in the same currency. It is not counted as income or spending."
        }
      >
        {open ? (
          <LookupsGate>
            <TransferForm transfer={transfer} onDone={() => onOpenChange(false)} />
          </LookupsGate>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}

function TransferForm({
  transfer,
  onDone,
}: {
  transfer?: Transfer | undefined;
  onDone: () => void;
}) {
  const user = useUser();
  const today = todayIn(user.time_zone);
  const { accounts, accountById, accountName } = useLookups();
  const { create, update } = useTransferMutations();
  const active = accounts.filter((a) => !a.archived);

  const { register, handleSubmit, formState, setError, control, setValue, getValues } =
    useForm<Values>({
      resolver: zodResolver(makeSchema(today)),
      defaultValues: {
        from_account_id: transfer?.from_account_id ?? active[0]?.id ?? "",
        to_account_id: transfer?.to_account_id ?? "",
        amount: transfer?.amount ?? "",
        date: transfer?.date ?? today,
        description: transfer?.description ?? "",
      },
    });
  const fromId = useWatch({ control, name: "from_account_id" });
  const from = accountById.get(fromId);
  const destinations = active.filter((a) => a.id !== fromId && a.currency === from?.currency);

  // Same-currency rule (FR-TRF-03): drop a destination that no longer matches the source.
  useEffect(() => {
    const to = getValues("to_account_id");
    if (to && !destinations.some((d) => d.id === to) && !transfer) setValue("to_account_id", "");
  }, [fromId, destinations, getValues, setValue, transfer]);

  const onSubmit = handleSubmit(async (v) => {
    const amount = normalizeMoneyInput(v.amount) ?? v.amount;
    const description = v.description.trim() || null;
    try {
      if (transfer) {
        const body: TransferUpdate = {};
        if (amount !== transfer.amount) body.amount = amount;
        if (v.date !== transfer.date) body.date = v.date;
        if (description !== transfer.description) body.description = description;
        if (Object.keys(body).length) await update.mutateAsync({ id: transfer.id, body });
        toast.success("Transfer saved.");
      } else {
        await create.mutateAsync({
          from_account_id: v.from_account_id,
          to_account_id: v.to_account_id,
          amount,
          date: v.date,
          description,
        });
        toast.success("Transfer recorded.");
      }
      onDone();
    } catch (err) {
      showFormError(err, setError, [
        "from_account_id",
        "to_account_id",
        "amount",
        "date",
        "description",
      ]);
    }
  });

  if (!transfer && active.length < 2) {
    return (
      <p className="text-fg-muted text-[13px]">
        You need at least two active accounts in the same currency to make a transfer.
      </p>
    );
  }

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      {transfer ? (
        <p className="bg-raised rounded-md px-3 py-2.5 text-[13px]">
          {accountName(transfer.from_account_id)} → {accountName(transfer.to_account_id)}
        </p>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="From" error={formState.errors.from_account_id?.message}>
            <Select {...register("from_account_id")}>
              {active.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} ({a.currency})
                </option>
              ))}
            </Select>
          </Field>
          <Field
            label="To"
            error={formState.errors.to_account_id?.message}
            hint={
              destinations.length === 0
                ? `No other active ${from?.currency ?? ""} account.`
                : undefined
            }
          >
            <Select {...register("to_account_id")} disabled={destinations.length === 0}>
              <option value="">Choose…</option>
              {destinations.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </Select>
          </Field>
        </div>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          label={`Amount${from ? ` (${from.currency})` : transfer ? ` (${transfer.currency})` : ""}`}
          error={formState.errors.amount?.message}
        >
          <Input
            inputMode="decimal"
            placeholder="0.00"
            className="num"
            autoFocus
            {...register("amount")}
          />
        </Field>
        <Field label="Date" error={formState.errors.date?.message}>
          <Input type="date" max={today} {...register("date")} />
        </Field>
      </div>
      <Field label="Description" error={formState.errors.description?.message}>
        <Input placeholder="e.g. Monthly savings" {...register("description")} />
      </Field>
      <div className="mt-1 flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" loading={formState.isSubmitting}>
          {transfer ? "Save transfer" : "Make transfer"}
        </Button>
      </div>
    </form>
  );
}
