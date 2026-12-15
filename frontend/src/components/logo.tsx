export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2.5">
      <svg viewBox="0 0 32 32" className="size-7" aria-hidden>
        <rect width="32" height="32" rx="8" className="fill-raised" />
        <path
          d="M9 22V10h7.5a4.5 4.5 0 0 1 0 9H13"
          fill="none"
          className="stroke-accent"
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      {compact ? null : (
        <span className="font-display text-fg text-[17px] font-semibold tracking-[-0.01em]">
          PFMS
        </span>
      )}
    </span>
  );
}
