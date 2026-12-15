import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import type { Budget, BudgetUpdate } from "@/lib/api/types";
import { useUser } from "@/lib/auth/auth-context";
import { env } from "@/lib/env";
import { normalizeMoneyInput } from "@/lib/format/money";
import { showFormError } from "@/lib/forms";
import { useLookups } from "@/lib/lookups";
import { useBudgetMutations } from "./api";

const schema = z.object({
  category_id: z.string().min(1, "Choose a spending category."),
  currency: z.string().length(3),
  month: z.string().regex(/^\d{4}-(0[1-9]|1[0-2])$/, "Choose a month."),
  amount: z
    .string()
    .min(1, "Enter a limit.")
    .refine((v) => normalizeMoneyInput(v) !== null, "Use a positive number with up to 2 decimals.")
    .refine((v) => Number(normalizeMoneyInput(v) ?? 0) > 0, "The limit must be greater than 0."),
});
type Values = z.infer<typeof schema>;

export function BudgetFormDialog({
  open,
  onOpenChange,
  budget,
  month,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  budget?: Budget | undefined;
  month: string;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        title={budget ? "Edit budget" : "New budget"}
        description="A monthly spending limit for one expense category in one currency."
      >
        {open ? (
          <BudgetForm budget={budget} month={month} onDone={() => onOpenChange(false)} />
        ) : null}
      </DialogContent>
    </Dialog>
  );
}

function BudgetForm({
  budget,
  month,
  onDone,
}: {
  budget?: Budget | undefined;
  month: string;
  onDone: () => void;
}) {
  const user = useUser();
  const { categories } = useLookups();
  const { create, update } = useBudgetMutations();
  const expenseCategories = categories
    .filter((c) => c.type === "expense")
    .sort((a, b) => a.name.localeCompare(b.name));
  const { register, handleSubmit, formState, setError } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      category_id: budget?.category_id ?? "",
      currency: budget?.currency ?? user.default_currency,
      month: budget?.month ?? month,
      amount: budget?.amount ?? "",
    },
  });

  const onSubmit = handleSubmit(async (v) => {
    const values = { ...v, amount: normalizeMoneyInput(v.amount) ?? v.amount };
    try {
      if (budget) {
        const body: BudgetUpdate = {};
        for (const key of ["category_id", "currency", "month", "amount"] as const)
          if (values[key] !== budget[key]) body[key] = values[key];
        if (Object.keys(body).length) await update.mutateAsync({ id: budget.id, body });
        toast.success("Budget saved.");
      } else {
        await create.mutateAsync(values);
        toast.success("Budget created.");
      }
      onDone();
    } catch (err) {
      showFormError(err, setError, ["category_id", "currency", "month", "amount"]);
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
      <Field label="Category" error={formState.errors.category_id?.message}>
        <Select autoFocus {...register("category_id")}>
          <option value="">Choose…</option>
          {expenseCategories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </Select>
      </Field>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Month" error={formState.errors.month?.message}>
          <Input type="month" {...register("month")} />
        </Field>
        <Field label="Currency" error={formState.errors.currency?.message}>
          <Select {...register("currency")}>
            {env.currencies.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Limit" error={formState.errors.amount?.message}>
          <Input inputMode="decimal" placeholder="0.00" className="num" {...register("amount")} />
        </Field>
      </div>
      <p className="text-fg-subtle text-xs">
        Spending counts expenses in this category, in accounts of this currency, dated in this
        month. Transfers never count.
      </p>
      <div className="mt-1 flex justify-end gap-2">
        <Button type="button" variant="secondary" onClick={onDone}>
          Cancel
        </Button>
        <Button type="submit" loading={formState.isSubmitting}>
          {budget ? "Save budget" : "Create budget"}
        </Button>
      </div>
    </form>
  );
}
