"use client";

import { useLayoutEffect, useRef } from "react";

type Props = { label: string; onClose: () => void; children: React.ReactNode };

/**
 * A panel that slides up over the page on small screens. Closes with the button, a tap outside,
 * Esc, or the back button on Android. It's a real <dialog>, so the page behind can't be used meanwhile.
 */
export function Sheet({ label, onClose, children }: Props) {
  const ref = useRef<HTMLDialogElement>(null);

  useLayoutEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);

  return (
    <dialog
      ref={ref}
      aria-label={label}
      // "close" arrives a moment late; ignore it if the dialog was opened again meanwhile.
      onClose={() => !ref.current?.open && onClose()}
      onClick={(e) => e.target === e.currentTarget && ref.current?.close()}
      className="sheet fixed inset-x-0 top-auto bottom-0 m-0 mx-auto max-h-[90dvh] w-full max-w-[640px] overflow-y-auto overscroll-contain rounded-t-[28px] bg-card text-ink"
    >
      <div className="sticky top-0 z-10 flex justify-end bg-card/90 px-4 pt-3 pb-1 backdrop-blur">
        <button
          type="button"
          onClick={() => ref.current?.close()}
          className="press min-h-11 rounded-full bg-lav px-5 text-sm font-extrabold text-violet-dark"
        >
          ✕ Close
        </button>
      </div>
      <div className="flex flex-col gap-[18px] px-5 pt-1 pb-[max(24px,env(safe-area-inset-bottom))]">{children}</div>
    </dialog>
  );
}
