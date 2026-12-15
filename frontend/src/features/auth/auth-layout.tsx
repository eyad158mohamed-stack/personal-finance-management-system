import type { ReactNode } from "react";
import { Link } from "react-router";
import { Logo } from "@/components/logo";

const FACTS = [
  {
    title: "Every currency kept apart",
    body: "Balances and reports are grouped by currency. Nothing is converted behind your back.",
  },
  {
    title: "Transfers are not spending",
    body: "Moving money between your own accounts changes balances, never income or expenses.",
  },
  {
    title: "Budgets that track themselves",
    body: "Set a monthly limit per category and watch spending against it as you record expenses.",
  },
];

export function AuthLayout({
  title,
  description,
  children,
  footer,
}: {
  title: string;
  description?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <aside className="border-line bg-surface relative hidden flex-col justify-between overflow-hidden border-r p-10 lg:flex">
        <Link to="/" className="w-fit" aria-label="PFMS home">
          <Logo />
        </Link>
        <div className="max-w-md">
          <p className="font-display text-fg text-[40px] leading-[1.05] font-semibold tracking-[-0.02em]">
            Know where every pound, dollar and riyal went.
          </p>
          <dl className="mt-10 space-y-6">
            {FACTS.map((f) => (
              <div key={f.title} className="border-accent/60 border-l-2 pl-4">
                <dt className="text-fg text-sm font-medium">{f.title}</dt>
                <dd className="text-fg-muted mt-1 text-[13px] leading-relaxed">{f.body}</dd>
              </div>
            ))}
          </dl>
        </div>
        <p className="text-fg-subtle text-xs">Personal Finance Management System</p>
      </aside>
      <main className="flex flex-col px-5 py-8 sm:px-10">
        <Link to="/" className="mb-10 w-fit lg:hidden" aria-label="PFMS home">
          <Logo />
        </Link>
        <div className="mx-auto flex w-full max-w-[400px] flex-1 flex-col justify-center pb-10">
          <h1 className="font-display text-[28px] leading-tight font-semibold tracking-[-0.01em]">
            {title}
          </h1>
          {description ? (
            <p className="text-fg-muted mt-2 text-[13px] leading-relaxed">{description}</p>
          ) : null}
          <div className="mt-7">{children}</div>
          {footer ? <div className="text-fg-muted mt-6 text-[13px]">{footer}</div> : null}
        </div>
      </main>
    </div>
  );
}
