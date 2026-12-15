import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { ACCOUNT_TYPES, type Account } from "@/lib/api/types";
import { useUser } from "@/lib/auth/auth-context";
import { env } from "@/lib/env";
import { normalizeMoneyInput } from "@/lib/format/money";
import { showFormError } from "@/lib/forms";
import { ACCOUNT_TYPE_LABELS } from "@/lib/utils";
import { useAccountMutations } from "./api";

const schema = z.object({
  name: z
    .string()
    .trim()
    .min(1, "Give the account a name.")
    .max(100, "Use at most 100 characters."),
  type: z.enum(ACCOUNT_TYPES),
  currency: z.string().length(3),
  opening_balance: z
    .string()
    .refine((v) => v.trim() === "" || normalizeMoneyInput(v, { allowNegative: true }) !== null, {
      error: "Use a number with up to 2 decimals, for example 1500 or -20.50.",
    }),
});
type Values = z.infer<typeof schema>;

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  account?: Account | undefined;
}

export function AccountFormDialog({ open, onOpenChange, account }: Props) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        title={account ? "Edit account" : "New account"}
        description={
          account
            ? "Type and opening balance can't change after creation."
            : "A place where money is held, like a bank account or a wallet."
        }
      >
        {open ? <AccountForm account={account} onDone={() => onOpenChange(false)} /> : null}
      </DialogContent>
    </Dialog>
  );
}

function AccountForm({ account, onDone }: { account?: Account | undefined; onDone: () => void }) {
  const user = useUser();
  const { create, update } = useAccountMutations();
  const { register, handleSubmit, formState, setError } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: account?.name ?? "",
      type: account?.type ?? "checking",
      currency: account?.currency ?? user.default_currency,
      opening_balance: account?.opening_balance ?? "",
    },
  });

  const onSubmit = handleSubmit(async (v) => {
    try {
      if (account) {
        const body: { name?: string; currency?: string } = {};
        if (v.name.trim() !== account.name) body.name = v.name.trim();
        if (v.currency !== account.currency) body.currency = v.currency;
        if (Object.keys(body).length) await update.mutateAsync({ id: account.id, body });
        toast.success("Account saved.");
      } else {
        await create.mutateAsync({
          name: v.name.trim(),
          type: v.type,
          currency: v.currency,
          opening_balance:
            normalizeMoneyInput(v.opening_balance || "0", { allowNegative: true }) ?? "0",
        });
        toast.success("Account created.");
      }
      onDone();
    } catch (err) {
      showFormError(err, setError, ["name", "type", "currency", "opening_balance"]);
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <Field label="Name" error={formState.errors.name?.message}>
        <Input autoFocus placeholder="e.g. Main checking" {...register("name")} />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Type" error={formState.errors.type?.message}>
          <Select disabled={!!account} {...register("type")}>
            {ACCOUNT_TYPES.map((t) => (
              <option key={t} value={t}>
                {ACCOUNT_TYPE_LABELS[t]}
              </option>
            ))}
          </Select>
        </Field>
        <Field
          label="Currency"
          error={formState.errors.currency?.message}
          hint={account ? "Locked once the account has transactions or transfers." : undefined}
        >
          <Select {...register("currency")}>
            {[...new Set([...env.currencies, account?.currency ?? user.default_currency])].map(
              (c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ),
            )}
          </Select>
        </Field>
      </div>
      <Field
        label="Opening balance"
        error={formState.errors.opening_balance?.message}
        hint={
          account
            ? undefined
            : "What the account held before you started tracking. Can be negative, e.g. for a card."
        }
      >
        <Input
          inputMode="decimal"
          placeholder="0.00"
          disabled={!!account}
          className="num"
          {...register("opening_balance")}
        />
      </Field>
      <div className="mt-2 flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" loading={formState.isSubmitting}>
          {account ? "Save account" : "Create account"}
        </Button>
      </div>
    </form>
  );
}
