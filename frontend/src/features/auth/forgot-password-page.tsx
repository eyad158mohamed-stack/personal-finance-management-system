import { zodResolver } from "@hookform/resolvers/zod";
import { MailCheck } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link } from "react-router";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { errorMessage } from "@/lib/api/errors";
import { env } from "@/lib/env";
import { authApi } from "./api";
import { AuthLayout } from "./auth-layout";

const schema = z.object({ email: z.string().trim().min(1, "Enter your email address.") });

export function ForgotPasswordPage() {
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { register, handleSubmit, formState } = useForm({
    resolver: zodResolver(schema),
    defaultValues: { email: "" },
  });

  const onSubmit = handleSubmit(async ({ email }) => {
    setError(null);
    try {
      await authApi.requestReset(email);
      setSent(true);
    } catch (err) {
      setError(errorMessage(err));
    }
  });

  const back = (
    <Link to="/sign-in" className="text-accent font-medium hover:underline">
      Back to sign in
    </Link>
  );

  if (sent) {
    return (
      <AuthLayout title="Check your email" footer={back}>
        <div className="border-line bg-surface flex gap-3 rounded-lg border p-4">
          <MailCheck className="text-accent mt-0.5 size-5 shrink-0" aria-hidden />
          <p className="text-fg-muted text-[13px] leading-relaxed">
            If that email belongs to an account, a link to reset the password is on its way. The
            link works once and expires soon.
          </p>
        </div>
        {env.resetEmailDisabled ? <DemoNotice /> : null}
      </AuthLayout>
    );
  }

  return (
    <AuthLayout
      title="Reset your password"
      description="Enter the email you signed up with and we'll send a reset link."
      footer={back}
    >
      {env.resetEmailDisabled ? <DemoNotice /> : null}
      <form onSubmit={onSubmit} noValidate className="mt-4 flex flex-col gap-4">
        {error ? (
          <div
            role="alert"
            className="border-negative/40 bg-negative-soft text-negative rounded-md border px-3 py-2.5 text-[13px]"
          >
            {error}
          </div>
        ) : null}
        <Field label="Email" error={formState.errors.email?.message}>
          <Input type="email" autoComplete="email" autoFocus {...register("email")} />
        </Field>
        <Button type="submit" size="lg" loading={formState.isSubmitting}>
          Send reset link
        </Button>
      </form>
    </AuthLayout>
  );
}

function DemoNotice() {
  return (
    <p
      role="note"
      className="border-warning/40 bg-warning-soft text-warning mt-4 rounded-md border px-3 py-2.5 text-[13px] leading-relaxed"
    >
      This demo server does not send email, so no reset message will arrive. Create a new account
      instead, or ask the administrator.
    </p>
  );
}
