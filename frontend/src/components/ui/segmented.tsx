import { ToggleGroup } from "radix-ui";
import { cn } from "@/lib/utils";

interface SegmentedProps<T extends string> {
  value: T;
  onChange: (value: T) => void;
  options: readonly { value: T; label: string }[];
  label: string;
  className?: string;
}

/** Single-choice segmented control (radio semantics via Radix ToggleGroup). */
export function Segmented<T extends string>({
  value,
  onChange,
  options,
  label,
  className,
}: SegmentedProps<T>) {
  return (
    <ToggleGroup.Root
      type="single"
      value={value}
      onValueChange={(v) => v && onChange(v as T)}
      aria-label={label}
      className={cn("border-line bg-surface inline-flex rounded-md border p-0.5", className)}
    >
      {options.map((o) => (
        <ToggleGroup.Item
          key={o.value}
          value={o.value}
          className="text-fg-muted hover:text-fg data-[state=on]:bg-raised data-[state=on]:text-fg h-7 cursor-pointer rounded-[5px] px-3 text-[13px] transition-colors data-[state=on]:shadow-[inset_0_0_0_1px_var(--line-strong)]"
        >
          {o.label}
        </ToggleGroup.Item>
      ))}
    </ToggleGroup.Root>
  );
}
