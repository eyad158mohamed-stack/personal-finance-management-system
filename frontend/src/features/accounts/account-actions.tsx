import { Archive, ArchiveRestore, MoreHorizontal, Pencil, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown";
import { ApiError, errorMessage } from "@/lib/api/errors";
import type { Account } from "@/lib/api/types";
import { useAccountMutations } from "./api";
import { AccountFormDialog } from "./account-form";

export function AccountActions({
  account,
  onDeleted,
}: {
  account: Account;
  onDeleted?: () => void;
}) {
  const { archive, remove } = useAccountMutations();
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const toggleArchive = async () => {
    try {
      await archive.mutateAsync({ id: account.id, archived: !account.archived });
      toast.success(account.archived ? "Account restored." : "Account archived.");
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  const doDelete = async () => {
    try {
      await remove.mutateAsync(account.id);
      toast.success("Account deleted.");
      setDeleting(false);
      onDeleted?.();
    } catch (err) {
      setDeleting(false);
      toast.error(
        err instanceof ApiError && err.code === "account_in_use"
          ? "This account has transactions or transfers, so it can't be deleted. Archive it instead."
          : errorMessage(err),
      );
    }
  };

  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${account.name}`}>
            <MoreHorizontal />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent>
          <DropdownMenuItem onSelect={() => setEditing(true)}>
            <Pencil /> Edit
          </DropdownMenuItem>
          <DropdownMenuItem onSelect={() => void toggleArchive()}>
            {account.archived ? <ArchiveRestore /> : <Archive />}{" "}
            {account.archived ? "Unarchive" : "Archive"}
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem danger onSelect={() => setDeleting(true)}>
            <Trash2 /> Delete
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <AccountFormDialog open={editing} onOpenChange={setEditing} account={account} />
      <ConfirmDialog
        open={deleting}
        onOpenChange={setDeleting}
        title={`Delete ${account.name}?`}
        description="Only accounts with no transactions or transfers can be deleted. This can't be undone. To keep the history, archive the account instead."
        confirmLabel="Delete account"
        pending={remove.isPending}
        onConfirm={() => void doDelete()}
      />
    </>
  );
}
