import { zodResolver } from "@hookform/resolvers/zod";
import { Lock, MoreHorizontal, Pencil, Plus, Tags, Trash2 } from "lucide-react";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { PageHeader } from "@/components/page-header";
import { EmptyState, ErrorState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { Segmented } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip } from "@/components/ui/tooltip";
import { ApiError, errorMessage } from "@/lib/api/errors";
import type { Category, CategoryType } from "@/lib/api/types";
import { showFormError } from "@/lib/forms";
import { useCategories, useCategoryMutations } from "./api";

export function CategoriesPage() {
  const categories = useCategories();
  const [creating, setCreating] = useState(false);
  const [renaming, setRenaming] = useState<Category | null>(null);
  const [deleting, setDeleting] = useState<Category | null>(null);
  const all = categories.data ?? [];

  return (
    <>
      <PageHeader
        title="Categories"
        description="Built-in categories are shared and can't be changed. Add your own for anything they don't cover."
        actions={
          <Button onClick={() => setCreating(true)}>
            <Plus /> New category
          </Button>
        }
      />
      {categories.isPending ? (
        <div className="grid gap-4 md:grid-cols-2">
          <Skeleton className="h-80" />
          <Skeleton className="h-80" />
        </div>
      ) : categories.isError ? (
        <Card>
          <ErrorState error={categories.error} onRetry={() => void categories.refetch()} />
        </Card>
      ) : all.length === 0 ? (
        <Card>
          <EmptyState icon={<Tags />} title="No categories" />
        </Card>
      ) : (
        <div className="grid items-start gap-4 md:grid-cols-2">
          {(["expense", "income"] as const).map((type) => (
            <CategoryList
              key={type}
              type={type}
              items={all.filter((c) => c.type === type)}
              onRename={setRenaming}
              onDelete={setDeleting}
            />
          ))}
        </div>
      )}
      <CategoryDialog open={creating} onOpenChange={setCreating} />
      <CategoryDialog
        open={!!renaming}
        onOpenChange={(o) => !o && setRenaming(null)}
        category={renaming ?? undefined}
      />
      {deleting ? (
        <DeleteCategory category={deleting} all={all} onClose={() => setDeleting(null)} />
      ) : null}
    </>
  );
}

function CategoryList({
  type,
  items,
  onRename,
  onDelete,
}: {
  type: CategoryType;
  items: Category[];
  onRename: (c: Category) => void;
  onDelete: (c: Category) => void;
}) {
  const sorted = [...items].sort(
    (a, b) => Number(a.is_system) - Number(b.is_system) || a.name.localeCompare(b.name),
  );
  return (
    <Card>
      <CardHeader
        title={type === "expense" ? "Expense categories" : "Income categories"}
        description={`${items.length} categor${items.length === 1 ? "y" : "ies"}`}
      />
      <ul className="divide-line border-line divide-y border-t">
        {sorted.map((c) => (
          <li
            key={c.id}
            className="flex min-h-12 items-center justify-between gap-3 py-1.5 pr-3 pl-5"
          >
            <span className="flex min-w-0 items-center gap-2 text-[13.5px]">
              <span
                className={`size-2 shrink-0 rounded-full ${type === "income" ? "bg-positive" : "bg-negative"}`}
                aria-hidden
              />
              <span className="truncate">{c.name}</span>
            </span>
            {c.is_system ? (
              <Tooltip content="Built-in category: it can't be renamed or deleted.">
                <span tabIndex={0} className="inline-flex">
                  <Badge tone="outline">
                    <Lock className="size-3" aria-hidden /> Built-in
                  </Badge>
                </span>
              </Tooltip>
            ) : (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${c.name}`}>
                    <MoreHorizontal />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent>
                  <DropdownMenuItem onSelect={() => onRename(c)}>
                    <Pencil /> Rename
                  </DropdownMenuItem>
                  <DropdownMenuItem danger onSelect={() => onDelete(c)}>
                    <Trash2 /> Delete
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}

const schema = z.object({
  name: z.string().trim().min(1, "Enter a name.").max(100, "Use at most 100 characters."),
  type: z.enum(["income", "expense"]),
});
type Values = z.infer<typeof schema>;

function CategoryDialog({
  open,
  onOpenChange,
  category,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  category?: Category | undefined;
}) {
  const { create, rename } = useCategoryMutations();
  const { register, handleSubmit, formState, setError, reset, control, setValue } = useForm<Values>(
    {
      resolver: zodResolver(schema),
      values: { name: category?.name ?? "", type: category?.type ?? "expense" },
    },
  );
  const type = useWatch({ control, name: "type" });
  const onSubmit = handleSubmit(async (v) => {
    try {
      if (category) await rename.mutateAsync({ id: category.id, name: v.name.trim() });
      else await create.mutateAsync({ name: v.name.trim(), type: v.type });
      toast.success(category ? "Category renamed." : "Category created.");
      reset();
      onOpenChange(false);
    } catch (err) {
      showFormError(err, setError, ["name", "type"]);
    }
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title={category ? "Rename category" : "New category"}>
        <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
          {category ? null : (
            <Segmented
              label="Category type"
              value={type}
              onChange={(t) => setValue("type", t)}
              options={[
                { value: "expense", label: "Expense" },
                { value: "income", label: "Income" },
              ]}
              className="self-start"
            />
          )}
          <Field label="Name" error={formState.errors.name?.message}>
            <Input autoFocus {...register("name")} />
          </Field>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={formState.isSubmitting}>
              {category ? "Rename" : "Create category"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Deleting a used category needs a replacement of the same type (ADR-0018/0026). */
function DeleteCategory({
  category,
  all,
  onClose,
}: {
  category: Category;
  all: Category[];
  onClose: () => void;
}) {
  const { remove } = useCategoryMutations();
  const [needsReplacement, setNeedsReplacement] = useState(false);
  const [replacement, setReplacement] = useState("");
  const options = all.filter((c) => c.type === category.type && c.id !== category.id);

  const run = async () => {
    try {
      await remove.mutateAsync({ id: category.id, replacementId: replacement || undefined });
      toast.success(replacement ? "Category deleted and its records moved." : "Category deleted.");
      onClose();
    } catch (err) {
      if (err instanceof ApiError && err.code === "category_in_use") setNeedsReplacement(true);
      else toast.error(errorMessage(err));
    }
  };

  return (
    <ConfirmDialog
      open
      onOpenChange={(o) => !o && onClose()}
      title={`Delete ${category.name}?`}
      description={
        needsReplacement
          ? "Transactions or budgets use this category. Choose where to move them, then delete."
          : "If any transactions or budgets use it, you'll be asked where to move them."
      }
      confirmLabel={needsReplacement ? "Move and delete" : "Delete category"}
      pending={remove.isPending}
      onConfirm={() => {
        if (needsReplacement && !replacement) {
          toast.error("Choose a replacement category first.");
          return;
        }
        void run();
      }}
    >
      {needsReplacement ? (
        <Field label="Move records to" className="mt-4">
          <Select value={replacement} onChange={(e) => setReplacement(e.target.value)}>
            <option value="">Choose…</option>
            {options.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </Select>
        </Field>
      ) : null}
    </ConfirmDialog>
  );
}
