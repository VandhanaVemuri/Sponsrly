"use client";

export function Toast({ text }: { text: string | null }) {
  if (!text) return null;
  return (
    <div
      role="status"
      className="toast fixed bottom-7 left-1/2 z-30 flex max-w-[90vw] items-center gap-3 rounded-full bg-toast px-5 py-3.5 text-sm font-bold text-white shadow-[0_16px_40px_rgba(36,30,58,.3)]"
    >
      <span className="pop inline-flex h-[26px] w-[26px] shrink-0 items-center justify-center rounded-full bg-mint">✓</span>
      <span>{text}</span>
    </div>
  );
}
