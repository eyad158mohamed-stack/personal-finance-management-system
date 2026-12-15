import type { Money as MoneyValue } from "@/lib/api/types";
import { formatMoney, isNegative, isZero } from "@/lib/format/money";
import { cn } from "@/lib/utils";

interface MoneyProps {
  amount: MoneyValue;
  currency: string;
  /** "flow": colour by sign (income/expense direction). "plain": no colour. */
  tone?: "flow" | "plain";
  /** Show an explicit sign. Expenses passed as positive amounts use `negate`. */
  sign?: "auto" | "always";
  negate?: boolean;
  className?: string;
}

/** A money figure: tabular digits, exact decimal formatting, optional direction colour. */
export function Money({
  amount,
  currency,
  tone = "plain",
  sign = "auto",
  negate,
  className,
}: MoneyProps) {
  const value =
    negate && !isZero(amount) ? (isNegative(amount) ? amount.slice(1) : `-${amount}`) : amount;
  const negative = isNegative(value);
  return (
    <span
      className={cn(
        "num whitespace-nowrap",
        tone === "flow" && !isZero(value) && (negative ? "text-negative" : "text-positive"),
        className,
      )}
    >
      {formatMoney(value, currency, { sign })}
    </span>
  );
}
