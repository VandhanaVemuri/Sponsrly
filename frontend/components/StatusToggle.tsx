"use client";

type Props = { applied: boolean; onChange: (applied: boolean) => void; label: string; big?: boolean };

/** Two buttons, "Not applied" and "Applied"; the current one is highlighted. */
export function StatusToggle({ applied, onChange, label, big }: Props) {
  const size = big ? "min-h-[46px] flex-1 text-[15px]" : "min-h-[38px] px-4 text-[13px]";
  const off = "text-muted hover:text-ink";
  return (
    <div role="group" aria-label={label} className={`flex gap-1 rounded-full bg-lav-2 p-1 ${big ? "w-full" : ""}`}>
      <button
        type="button"
        aria-pressed={!applied}
        onClick={() => applied && onChange(false)}
        className={`press rounded-full font-extrabold ${size} ${applied ? off : "bg-sun-soft text-sun-ink"}`}
      >
        Not applied
      </button>
      <button
        type="button"
        aria-pressed={applied}
        onClick={() => !applied && onChange(true)}
        className={`press rounded-full font-extrabold ${size} ${applied ? "bg-mint-soft text-mint-ink" : off}`}
      >
        {applied ? "✓ " : ""}Applied
      </button>
    </div>
  );
}
