import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { LogOut } from "lucide-react";
import { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { Segmented } from "@/components/ui/segmented";
import { authApi } from "@/features/auth/api";
import { PasswordInput } from "@/features/auth/password-input";
import { newPassword, PASSWORD_MIN } from "@/features/auth/schemas";
import { ApiError, errorMessage } from "@/lib/api/errors";
import type { UserProfile } from "@/lib/api/types";
import { useAuth, useUser } from "@/lib/auth/auth-context";
import { env } from "@/lib/env";
import { formatTimestamp } from "@/lib/format/dates";
import { showFormError } from "@/lib/forms";
import { keys } from "@/lib/query/client";
import { useTheme } from "@/lib/theme";

export function SettingsPage() {
  const user = useUser();
  return (
    <>
      <PageHeader
        title="Settings"
        description={`Signed in as ${user.email}. Member since ${formatTimestamp(user.created_at, user.time_zone)}.`}
      />
      <div className="grid max-w-3xl gap-4">
        <ProfileCard user={user} />
        <AppearanceCard />
        <PasswordCard />
        <SessionCard />
        <DeleteAccountCard />
      </div>
    </>
  );
}

function timeZones(current: string): string[] {
  let zones: string[];
  try {
    zones = Intl.supportedValuesOf("timeZone");
  } catch {
    zones = [];
  }
  return [...new Set(["UTC", current, ...zones])].sort();
}

const profileSchema = z.object({
  full_name: z.string().trim().min(1, "Enter your name.").max(100, "Use at most 100 characters."),
  default_currency: z.string().length(3),
  time_zone: z.string().min(1),
});
type ProfileValues = z.infer<typeof profileSchema>;

function ProfileCard({ user }: { user: UserProfile }) {
  const qc = useQueryClient();
  const zones = useMemo(() => timeZones(user.time_zone), [user.time_zone]);
  const browserZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const { register, handleSubmit, formState, setError, setValue, reset } = useForm<ProfileValues>({
    resolver: zodResolver(profileSchema),
    values: {
      full_name: user.full_name,
      default_currency: user.default_currency,
      time_zone: user.time_zone,
    },
  });

  const onSubmit = handleSubmit(async (v) => {
    const body: Partial<ProfileValues> = {};
    if (v.full_name.trim() !== user.full_name) body.full_name = v.full_name.trim();
    if (v.default_currency !== user.default_currency) body.default_currency = v.default_currency;
    if (v.time_zone !== user.time_zone) body.time_zone = v.time_zone;
    if (!Object.keys(body).length) return;
    try {
      const updated = await authApi.updateMe(body);
      qc.setQueryData(keys.me, updated);
      // Time zone moves "today" and the current month, so dated figures must reload.
      if (body.time_zone)
        await qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== keys.me[0] });
      reset({
        full_name: updated.full_name,
        default_currency: updated.default_currency,
        time_zone: updated.time_zone,
      });
      toast.success("Profile saved.");
    } catch (err) {
      showFormError(err, setError, ["full_name", "default_currency", "time_zone"]);
    }
  });

  return (
    <Card>
      <CardHeader title="Profile" />
      <CardBody>
        <form onSubmit={onSubmit} noValidate className="grid gap-4 sm:grid-cols-2">
          <Field
            label="Full name"
            error={formState.errors.full_name?.message}
            className="sm:col-span-2"
          >
            <Input autoComplete="name" {...register("full_name")} />
          </Field>
          <Field label="Email" hint="Email can't be changed.">
            <Input value={user.email} readOnly disabled />
          </Field>
          <Field
            label="Main currency"
            error={formState.errors.default_currency?.message}
            hint="Default for new accounts."
          >
            <Select {...register("default_currency")}>
              {[...new Set([...env.currencies, user.default_currency])].map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </Select>
          </Field>
          <Field
            label="Time zone"
            error={formState.errors.time_zone?.message}
            hint="Decides which day is “today” and where months start for budgets and reports."
            className="sm:col-span-2"
            labelAction={
              browserZone && browserZone !== user.time_zone ? (
                <button
                  type="button"
                  className="text-accent cursor-pointer text-xs hover:underline"
                  onClick={() => setValue("time_zone", browserZone, { shouldDirty: true })}
                >
                  Use {browserZone}
                </button>
              ) : undefined
            }
          >
            <Select {...register("time_zone")}>
              {zones.map((z) => (
                <option key={z} value={z}>
                  {z.replace(/_/g, " ")}
                </option>
              ))}
            </Select>
          </Field>
          <div className="sm:col-span-2">
            <Button type="submit" loading={formState.isSubmitting} disabled={!formState.isDirty}>
              Save profile
            </Button>
          </div>
        </form>
      </CardBody>
    </Card>
  );
}

function AppearanceCard() {
  const [theme, setTheme] = useTheme();
  return (
    <Card>
      <CardHeader
        title="Appearance"
        description="Saved on this device."
        action={
          <Segmented
            label="Theme"
            value={theme}
            onChange={setTheme}
            options={[
              { value: "dark", label: "Dark" },
              { value: "light", label: "Light" },
            ]}
          />
        }
      />
    </Card>
  );
}

const passwordSchema = z
  .object({
    current_password: z.string().min(1, "Enter your current password."),
    new_password: newPassword,
    confirm: z.string(),
  })
  .refine((v) => v.new_password === v.confirm, {
    path: ["confirm"],
    error: "The passwords don't match.",
  });
type PasswordValues = z.infer<typeof passwordSchema>;

function PasswordCard() {
  const { endSession } = useAuth();
  const { register, handleSubmit, formState, setError } = useForm<PasswordValues>({
    resolver: zodResolver(passwordSchema),
    defaultValues: { current_password: "", new_password: "", confirm: "" },
  });
  const onSubmit = handleSubmit(async (v) => {
    try {
      await authApi.changePassword(v.current_password, v.new_password);
      // The backend signs out every session (FR-AUTH-07), this one included.
      endSession("Password changed. Sign in again with the new password.");
    } catch (err) {
      if (err instanceof ApiError && err.code === "current_password_incorrect")
        setError("current_password", { message: "That isn't your current password." });
      else showFormError(err, setError, ["current_password", "new_password"]);
    }
  });
  return (
    <Card>
      <CardHeader
        title="Password"
        description="Changing it signs you out everywhere, including here."
      />
      <CardBody>
        <form onSubmit={onSubmit} noValidate className="grid gap-4 sm:grid-cols-2">
          <Field
            label="Current password"
            error={formState.errors.current_password?.message}
            className="sm:col-span-2"
          >
            <PasswordInput autoComplete="current-password" {...register("current_password")} />
          </Field>
          <Field
            label="New password"
            error={formState.errors.new_password?.message}
            hint={`At least ${PASSWORD_MIN} characters.`}
          >
            <PasswordInput autoComplete="new-password" {...register("new_password")} />
          </Field>
          <Field label="Repeat new password" error={formState.errors.confirm?.message}>
            <PasswordInput autoComplete="new-password" {...register("confirm")} />
          </Field>
          <div className="sm:col-span-2">
            <Button type="submit" variant="secondary" loading={formState.isSubmitting}>
              Change password
            </Button>
          </div>
        </form>
      </CardBody>
    </Card>
  );
}

function SessionCard() {
  const { signOut } = useAuth();
  const [pending, setPending] = useState(false);
  return (
    <Card>
      <CardHeader
        title="Session"
        description="Sign out of this browser tab. Closing the tab also ends the session."
        action={
          <Button
            variant="secondary"
            loading={pending}
            onClick={() => {
              setPending(true);
              void signOut();
            }}
          >
            <LogOut /> Sign out
          </Button>
        }
      />
    </Card>
  );
}

function DeleteAccountCard() {
  const user = useUser();
  const { endSession } = useAuth();
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState("");
  const [confirmText, setConfirmText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const ready =
    password.length > 0 && confirmText.trim().toLowerCase() === user.email.toLowerCase();

  const run = async () => {
    if (!ready) {
      setError("Type your email address and your password to confirm.");
      return;
    }
    setPending(true);
    setError(null);
    try {
      await authApi.deleteMe(password);
      endSession("Your account and all its data were deleted.");
    } catch (err) {
      setError(
        err instanceof ApiError && err.code === "current_password_incorrect"
          ? "That password isn't correct."
          : errorMessage(err),
      );
      setPending(false);
    }
  };

  return (
    <Card className="border-negative/30">
      <CardHeader
        title="Delete account"
        description="Permanently deletes your profile, accounts, transactions, transfers, budgets and categories."
        action={
          <Button variant="danger-ghost" onClick={() => setOpen(true)}>
            Delete account
          </Button>
        }
      />
      <ConfirmDialog
        open={open}
        onOpenChange={(o) => {
          setOpen(o);
          if (!o) {
            setPassword("");
            setConfirmText("");
            setError(null);
          }
        }}
        title="Delete your account?"
        description="Everything is removed immediately and can't be recovered."
        confirmLabel="Delete everything"
        pending={pending}
        confirmDisabled={!ready}
        onConfirm={() => void run()}
      >
        <div className="mt-4 grid gap-3">
          <Field
            label={
              <>
                Type <span className="font-semibold">{user.email}</span> to confirm
              </>
            }
          >
            <Input
              value={confirmText}
              onChange={(e) => setConfirmText(e.target.value)}
              autoComplete="off"
              spellCheck={false}
            />
          </Field>
          <Field label="Password" error={error ?? undefined}>
            <PasswordInput
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
            />
          </Field>
        </div>
      </ConfirmDialog>
    </Card>
  );
}
