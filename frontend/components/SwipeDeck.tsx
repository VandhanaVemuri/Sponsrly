"use client";

import { useEffect, useRef, useState } from "react";

import type { Job } from "@/lib/api";

import { CompanyLogo } from "./CompanyLogo";

type Props = {
  jobs: Job[]; // the ones still to decide on, best first
  saved: number;
  chips: (job: Job) => React.ReactNode;
  onDecide: (job: Job, keep: boolean) => void;
  onUndo: (() => void) | null; // null when there is nothing to undo
  onDetails: (job: Job) => void;
  more: { load: () => void; loading: boolean } | null; // null when there are no more jobs to load
};

const FAR = 110; // px: let go beyond this and the card leaves

/** One job at a time: right saves it for later, left skips it. By finger, mouse, buttons or arrow keys. */
export function SwipeDeck({ jobs, saved, chips, onDecide, onUndo, onDetails, more }: Props) {
  const [x, setX] = useState(0);
  const [dragging, setDragging] = useState(false);
  const from = useRef<number | null>(null);
  const leaving = useRef<ReturnType<typeof setTimeout>>(undefined);
  const box = useRef<HTMLDivElement>(null);
  const [job, next] = jobs;

  useEffect(() => {
    box.current?.focus(); // so the arrow keys work right away
    return () => clearTimeout(leaving.current);
  }, []);

  function decide(keep: boolean) {
    if (!job || leaving.current) return;
    from.current = null;
    setDragging(false);
    setX(keep ? 700 : -700);
    leaving.current = setTimeout(() => {
      leaving.current = undefined;
      setX(0);
      onDecide(job, keep);
    }, 220);
  }

  function drop() {
    if (from.current === null) return;
    from.current = null;
    setDragging(false);
    if (Math.abs(x) > FAR) decide(x > 0);
    else setX(0);
  }

  if (!job) {
    return (
      <div className="flex flex-col items-center gap-3 rounded-3xl bg-lav-2 px-6 py-12 text-center">
        <p className="font-display text-xl font-semibold">{more ? "That's all for now" : "You've seen every job here"}</p>
        <p className="text-sm text-muted">
          {saved ? `You have ${saved} saved ${saved === 1 ? "job. Find it" : "jobs. Find them"} under Applications.` : "Nothing saved yet."}
        </p>
        {more && (
          <button onClick={more.load} disabled={more.loading} className="press min-h-12 rounded-full bg-violet px-7 text-sm font-extrabold text-white disabled:opacity-60">
            {more.loading ? "Loading…" : "Show more jobs"}
          </button>
        )}
        {onUndo && <button onClick={onUndo} className="min-h-11 px-4 text-sm font-bold text-link underline">Undo the last one</button>}
      </div>
    );
  }

  return (
    <div
      ref={box}
      tabIndex={-1}
      onKeyDown={(e) => {
        if (e.key === "ArrowRight") decide(true);
        if (e.key === "ArrowLeft") decide(false);
      }}
      className="flex flex-col gap-4 outline-none"
    >
      <p className="text-center text-sm text-muted">Swipe right to save, left to skip.<span className="hidden sm:inline"> Arrow keys work too.</span></p>
      <div className="relative -mx-5 overflow-x-clip px-5 pb-3">
        {next && <div aria-hidden="true" className="absolute inset-x-9 bottom-0 top-3 rounded-3xl border border-line bg-lav-2" />}
        <article
          key={job.id}
          onPointerDown={(e) => {
            if (leaving.current || !e.isPrimary || e.button !== 0) return;
            from.current = e.clientX;
            setDragging(true);
            e.currentTarget.setPointerCapture(e.pointerId);
          }}
          onPointerMove={(e) => from.current !== null && setX(e.clientX - from.current)}
          onPointerUp={drop}
          onPointerCancel={() => {
            from.current = null;
            setDragging(false);
            setX(0);
          }}
          style={{ transform: `translateX(${x}px) rotate(${x / 28}deg)`, transition: dragging ? "none" : "transform .22s ease-out" }}
          className="relative flex min-h-[270px] cursor-grab touch-pan-y select-none flex-col gap-4 rounded-3xl border border-line bg-card p-6 shadow-[0_10px_34px_rgba(106,75,239,.14)] active:cursor-grabbing"
        >
          <div className="flex items-center justify-between">
            <CompanyLogo company={job.company} size={60} />
            <span
              aria-hidden="true"
              style={{ opacity: Math.min(1, Math.abs(x) / FAR) }}
              className={`rounded-full px-4 py-1.5 text-sm font-extrabold ${x < 0 ? "bg-lav-2 text-soft" : "bg-pink-soft text-pink-ink"}`}
            >
              {x < 0 ? "Skip" : "♥ Save"}
            </span>
          </div>
          <div aria-live="polite">
            <h2 className="font-display text-[22px] font-semibold leading-tight">{job.title}</h2>
            <p className="mt-1 text-sm text-muted">
              {job.company} · {job.location || "Location not listed"}
            </p>
          </div>
          <div className="mt-auto">{chips(job)}</div>
        </article>
      </div>
      <div className="flex items-center justify-center gap-3">
        <button onClick={() => decide(false)} className="press min-h-[52px] flex-1 rounded-full bg-lav-2 text-[15px] font-extrabold text-soft">
          ✕ Skip
        </button>
        <button onClick={() => decide(true)} className="press glow-button min-h-[52px] flex-1 rounded-full bg-violet text-[15px] font-extrabold text-white">
          ♥ Save
        </button>
      </div>
      <div className="flex justify-between text-sm font-bold">
        <button onClick={onUndo ?? undefined} disabled={!onUndo} className="min-h-11 px-2 text-link underline disabled:opacity-40">Undo</button>
        <button onClick={() => onDetails(job)} className="min-h-11 px-2 text-link underline">See details</button>
      </div>
    </div>
  );
}
