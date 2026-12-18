"use client";

import { useState } from "react";

import { hasApplied, setApplicationStatus, type ApplicationStatus } from "@/lib/storage";

import { StatusToggle } from "./StatusToggle";

const COLORS = ["#6A4BEF", "#FF8FB1", "#FFC857", "#3CC9A0", "#7CC4FF"];
const SPARKS = Array.from({ length: 10 }, (_, i) => ({ deg: i * 36, color: COLORS[i % COLORS.length] }));

type Props = {
  job: { id: string; company: string; title: string; url: string };
  status: ApplicationStatus | undefined; // undefined or "later" until the student opens the company page
  onStatus: (status: ApplicationStatus) => void;
  big?: boolean;
};

/** A real link to the company's application page. Once opened, the student says whether they applied. */
export function ApplyButton({ job, status, onStatus, big }: Props) {
  const [burst, setBurst] = useState(false);
  const size = big ? "min-h-[52px] px-6 text-[15px] w-full justify-center" : "min-h-[44px] px-5 text-sm";

  function change(next: ApplicationStatus) {
    setApplicationStatus({ job_id: job.id, company: job.company, title: job.title, url: job.url }, next);
    onStatus(next);
    if (next === "applied") {
      setBurst(true);
      setTimeout(() => setBurst(false), 950);
    }
  }

  if (status && status !== "later") {
    return (
      <div className={`relative flex items-center gap-x-3 gap-y-1.5 ${big ? "flex-col" : "flex-wrap justify-end"}`}>
        <a href={job.url} target="_blank" rel="noopener noreferrer" className={`text-xs font-bold text-link underline ${big ? "order-last" : ""}`}>
          Open again
        </a>
        <StatusToggle
          applied={hasApplied(status)}
          onChange={(applied) => change(applied ? "applied" : "saved")}
          label={`Did you apply to ${job.title} at ${job.company}?`}
          big={big}
        />
        {burst && (
          <span className="pointer-events-none absolute inset-0">
            <span className="ripple" />
            {SPARKS.map((s) => (
              <span key={s.deg} className="spark" style={{ transform: `rotate(${s.deg}deg)` }}>
                <i style={{ background: s.color }} />
              </span>
            ))}
          </span>
        )}
      </div>
    );
  }

  return (
    <a
      href={job.url}
      target="_blank"
      rel="noopener noreferrer"
      onClick={() => change("saved")}
      aria-label={`Apply to ${job.title} at ${job.company} on their website (opens in a new tab)`}
      className={`press glow-button inline-flex items-center gap-2 rounded-full bg-violet font-extrabold text-white no-underline ${size}`}
    >
      {big ? "Apply on company site" : "Apply"}
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M7 17L17 7" />
        <path d="M8 7h9v9" />
      </svg>
    </a>
  );
}
