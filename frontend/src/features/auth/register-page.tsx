import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate } from "react-router";
import { toast } from "sonner";
import type { z } from "zod";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { useAuth } from "@/lib/auth/auth-context";
import { env } from "@/lib/env";
import { showFormError } from "@/lib/forms";
import { authApi } from "./api";
import { AuthLayout } from "./auth-layout";
import { PasswordInput } from "./password-input";
import { PASSWORD_MIN, registerSchema } from "./schemas";

type Values = z.infer<typeof registerSchema>;
const FIELDS = ["full_name", "email", "password", "default_currency"] as const;

/** Region from the browser locale ("en-EG" -> "EG"), only to suggest a currency. */
function browserCountry(): string | undefined {
  try {
    return new Intl.Locale(navigator.language).maximize().region;
  } catch {
    return undefined;
  }
}

export function RegisterPage() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const { register, handleSubmit, formState, setError, setValue, getFieldState } = useForm<Values>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      full_name: "",
      email: "",
      password: "",
      default_currency: env.currencies[0] ?? "EGP",
    },
  });

  // E-02: the backend's own country -> currency suggestion, used only as a default.
  useEffect(() => {
    let active = true;
    authApi
      .currencySuggestion(browserCountry())
      .then(({ currency }) => {
        if (
          active &&
          !getFieldState("default_currency").isDirty &&
          env.currencies.includes(currency)
        )
          setValue("default_currency", currency);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, [getFieldState, setValue]);

  const onSubmit = handleSubmit(async (values) => {
    try {
      await authApi.register(values);
    } catch (err) {
      showFormError(err, setError, FIELDS);
      return;
    }
    try {
      await signIn(values.email, values.password);
      toast.success("Your account is ready.");
      await navigate("/", { replace: true });
    } catch {
      toast.success("Your account is ready. Sign in to continue.");
      await navigate("/sign-in", { replace: true });
    }
  });

  return (
    <AuthLayout
      title="Create your account"
      description="Track accounts, spending and budgets in one place."
      footer={
        <>
          Already have an account?{" "}
          <Link to="/sign-in" className="text-accent font-medium hover:underline">
            Sign in
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
        <Field label="Full name" error={formState.errors.full_name?.message}>
          <Input autoComplete="name" autoFocus {...register("full_name")} />
        </Field>
        <Field label="Email" error={formState.errors.email?.message}>
          <Input type="email" autoComplete="email" {...register("email")} />
        </Field>
        <Field
          label="Password"
          error={formState.errors.password?.message}
          hint={`At least ${PASSWORD_MIN} characters. A short phrase is easier to remember.`}
        >
          <PasswordInput autoComplete="new-password" {...register("password")} />
        </Field>
        <Field
          label="Main currency"
          error={formState.errors.default_currency?.message}
          hint="New accounts use it unless you pick another."
        >
          <Select {...register("default_currency")}>
            {env.currencies.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </Select>
        </Field>
        <Button type="submit" size="lg" loading={formState.isSubmitting} className="mt-2">
          Create account
        </Button>
      </form>
    </AuthLayout>
  );
}
