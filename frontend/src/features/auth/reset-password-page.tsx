import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";
import type { z } from "zod";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { ApiError } from "@/lib/api/errors";
import { showFormError } from "@/lib/forms";
import { authApi } from "./api";
import { AuthLayout } from "./auth-layout";
import { PasswordInput } from "./password-input";
import { PASSWORD_MIN, resetSchema } from "./schemas";

type Values = z.infer<typeof resetSchema>;

/**
 * The emailed link is `<reset url>#token=...`. The token sits in the fragment, so it never
 * reaches a server log; it is read once and removed from the address bar and history.
 */
function takeTokenFromHash(): string | null {
  const params = new URLSearchParams(window.location.hash.slice(1));
  const token = params.get("token");
  if (token)
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
  return token;
}

export function ResetPasswordPage() {
  const [token] = useState(takeTokenFromHash);
  const [invalid, setInvalid] = useState(false);
  const navigate = useNavigate();
  const { register, handleSubmit, formState, setError } = useForm<Values>({
    resolver: zodResolver(resetSchema),
    defaultValues: { new_password: "", confirm: "" },
  });

  const onSubmit = handleSubmit(async (values) => {
    if (!token) return;
    try {
      await authApi.completeReset(token, values.new_password);
      toast.success("Password changed. Sign in with the new one.");
      await navigate("/sign-in", { replace: true });
    } catch (err) {
      if (err instanceof ApiError && err.code === "reset_token_invalid") setInvalid(true);
      else showFormError(err, setError, ["new_password"]);
    }
  });

  if (!token || invalid) {
    return (
      <AuthLayout
        title="This link can't be used"
        description="Reset links work once and expire after a short time. Request a new one to continue."
        footer={
          <Link to="/sign-in" className="text-accent font-medium hover:underline">
            Back to sign in
          </Link>
        }
      >
        <Button asChild size="lg" className="w-full">
          <Link to="/forgot-password">Request a new link</Link>
        </Button>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout
      title="Choose a new password"
      description="Signing in again will be needed on your other devices."
    >
      <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
        <Field
          label="New password"
          error={formState.errors.new_password?.message}
          hint={`At least ${PASSWORD_MIN} characters.`}
        >
          <PasswordInput autoComplete="new-password" autoFocus {...register("new_password")} />
        </Field>
        <Field label="Repeat new password" error={formState.errors.confirm?.message}>
          <PasswordInput autoComplete="new-password" {...register("confirm")} />
        </Field>
        <Button type="submit" size="lg" loading={formState.isSubmitting} className="mt-2">
          Change password
        </Button>
      </form>
    </AuthLayout>
  );
}
