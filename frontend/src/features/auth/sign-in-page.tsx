import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useLocation, useNavigate } from "react-router";
import type { z } from "zod";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { ApiError, errorMessage } from "@/lib/api/errors";
import { useAuth } from "@/lib/auth/auth-context";
import { AuthLayout } from "./auth-layout";
import { PasswordInput } from "./password-input";
import { signInSchema } from "./schemas";

type Values = z.infer<typeof signInSchema>;

export function SignInPage() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/";
  const [formError, setFormError] = useState<string | null>(null);
  const { register, handleSubmit, formState } = useForm<Values>({
    resolver: zodResolver(signInSchema),
    defaultValues: { email: "", password: "" },
  });

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      await signIn(values.email, values.password);
      await navigate(from, { replace: true });
    } catch (err) {
      // The backend answers every credential failure with the same 401 (no account enumeration).
      setFormError(
        err instanceof ApiError && err.status === 401
          ? "That email and password don't match an account."
          : errorMessage(err),
      );
    }
  });

  return (
    <AuthLayout
      title="Sign in"
      description="Welcome back. Sign in to see your accounts and budgets."
      footer={
        <>
          New here?{" "}
          <Link to="/register" className="text-accent font-medium hover:underline">
            Create an account
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
        {formError ? (
          <div
            role="alert"
            className="border-negative/40 bg-negative-soft text-negative rounded-md border px-3 py-2.5 text-[13px]"
          >
            {formError}
          </div>
        ) : null}
        <Field label="Email" error={formState.errors.email?.message}>
          <Input type="email" autoComplete="email" autoFocus {...register("email")} />
        </Field>
        <Field
          label="Password"
          error={formState.errors.password?.message}
          labelAction={
            <Link to="/forgot-password" className="text-fg-muted hover:text-accent text-xs">
              Forgot password?
            </Link>
          }
        >
          <PasswordInput autoComplete="current-password" {...register("password")} />
        </Field>
        <Button type="submit" size="lg" loading={formState.isSubmitting} className="mt-2">
          Sign in
        </Button>
      </form>
    </AuthLayout>
  );
}
