"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { type CSSProperties, useLayoutEffect, useRef, useState } from "react";

import { INTERVIEW_READY } from "@/lib/features";

import { AvaFace } from "./Interviewer";

// icon: the line drawing, in a 24 x 24 box. color: the tile behind it. glow: the light around the row when touched.
const PAGES = [
  { href: "/", glow: "#7c5cff", label: "Home", hint: "Start here", color: "bg-lav text-violet-dark", icon: "M3 11 12 4l9 7M6 9.5V20h12V9.5M10 20v-5h4v5" },
  { href: "/jobs", glow: "#3b82f6", label: "Jobs", hint: "Companies that sponsor", color: "bg-sky-soft text-sky-ink", icon: "M4 8h16v11H4zM9 8V5h6v3M4 13h16" },
  { href: "/analyze", glow: "#10b981", label: "Resume match", hint: "See how well you fit", color: "bg-mint-soft text-mint-ink", icon: "M6 3h9l4 4v14H6zM9.5 14l2 2 4-4.5" },
  { href: "/applications", glow: "#f5a524", label: "Applications", hint: "Track where you applied", color: "bg-sun-soft text-sun-ink", icon: "M21 3 10 14M21 3l-7 18-4-7-7-4z" },
  { href: "/opt", glow: "#f0508c", label: "OPT tracker", hint: "Count your days left", color: "bg-pink-soft text-pink-ink", icon: "M4 6h16v14H4zM4 10.5h16M8.5 3v4M15.5 3v4" },
  { href: "/interview", glow: "#7c5cff", label: "Mock interview", hint: INTERVIEW_READY ? "Practice with Ava" : "Coming soon", color: "bg-lav text-violet-dark", icon: "M9 6a3 3 0 0 1 6 0v5a3 3 0 0 1-6 0zM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" },
  { href: "/profile", glow: "#3b82f6", label: "Profile", hint: "Your account", color: "bg-sky-soft text-sky-ink", icon: "M8 8a4 4 0 1 0 8 0 4 4 0 1 0-8 0M4.5 20.5c1-4 4-5.5 7.5-5.5s6.5 1.5 7.5 5.5" },
];
const LOG_IN = { href: "/login", glow: "#10b981", label: "Log in", hint: "Save your work", color: "bg-mint-soft text-mint-ink", icon: "M14 4h5v16h-5M4 12h10M10.5 8l4 4-4 4" };

/**
 * The round menu button and the card of links that drops down under it.
 * It's a real <dialog>, so Esc or a tap outside (the menu button too) closes it and the page behind can't be used meanwhile.
 */
export function MenuPage({ loggedIn }: { loggedIn: boolean | null }) {
  const path = usePathname();
  const ref = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const pages = loggedIn === false ? [...PAGES, LOG_IN] : PAGES;

  // Next keeps a page you leave in the document. An open menu there would block the new page.
  useLayoutEffect(() => {
    const dialog = ref.current;
    return () => dialog?.close();
  }, []);

  return (
    <>
      <button
        type="button"
        aria-label="Open menu"
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => {
          ref.current?.showModal();
          ref.current?.focus(); // the panel itself, so no link looks selected before the student moves
          setOpen(true);
        }}
        className="menu-button press flex h-11 w-11 shrink-0 flex-col items-center justify-center gap-1 rounded-full bg-[#e3e0ee] text-[#15121f]"
      >
        <i />
        <i />
        <i />
      </button>

      <dialog
        ref={ref}
        tabIndex={-1}
        aria-label="Menu"
        onClose={() => setOpen(false)}
        onClick={(e) => e.target === e.currentTarget && ref.current?.close()}
        className="menu-page fixed bottom-auto left-auto m-0 w-[580px] rounded-[24px] bg-card p-0 text-ink"
      >
        <div className="p-3">
          <nav aria-label="Pages" className="grid gap-1 min-[560px]:grid-cols-2">
            {pages.map((p, i) => (
              <Link
                key={p.href}
                href={p.href}
                aria-current={path === p.href ? "page" : undefined}
                onClick={() => ref.current?.close()}
                className="menu-row flex min-h-[54px] items-center gap-3 rounded-2xl px-2.5 py-2 min-[560px]:last:odd:col-span-2 text-ink no-underline"
                style={{ animationDelay: `${i * 25}ms`, "--glow": p.glow } as CSSProperties}
              >
                <span className={`menu-icon grid h-10 w-10 shrink-0 place-items-center rounded-xl ${p.color}`}>
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d={p.icon} />
                  </svg>
                </span>
                <span className="min-w-0 flex-1 leading-tight">
                  <span className="block text-[15px] font-bold">{p.label}</span>
                  <span className="block text-[12.5px] text-muted">{path === p.href ? "You are here" : p.hint}</span>
                </span>
                <svg className="menu-arrow mr-2 shrink-0" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M5 12h14M13 6l6 6-6 6" />
                </svg>
              </Link>
            ))}
          </nav>
          {path !== "/interview" && (
            <Link
              href="/interview"
              onClick={() => ref.current?.close()}
              className="menu-ava relative mt-2 flex items-end gap-2 overflow-hidden rounded-[18px] pl-5 text-white no-underline"
            >
              <span className="flex-1 self-center py-3.5">
                <span className="block font-display text-[17px] font-semibold leading-tight">{INTERVIEW_READY ? "Interview coming up?" : "Meet Ava, your interviewer"}</span>
                <span className="mt-1 block text-[13px] text-white/85">{INTERVIEW_READY ? "Practice with Ava first →" : "Mock interviews are coming soon"}</span>
              </span>
              <AvaFace className="menu-ava-face -mb-1 mr-3 w-[96px] shrink-0" />
            </Link>
          )}
          {/* for screen readers and keyboards: everyone else taps outside or on the menu button */}
          <button
            type="button"
            onClick={() => ref.current?.close()}
            className="sr-only focus-visible:not-sr-only focus-visible:mt-2 focus-visible:min-h-11 focus-visible:w-full focus-visible:rounded-xl focus-visible:text-sm focus-visible:font-bold"
          >
            Close menu
          </button>
        </div>
      </dialog>
    </>
  );
}
