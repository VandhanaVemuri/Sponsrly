"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { ApplyButton } from "@/components/ApplyButton";
import { CompanyLogo } from "@/components/CompanyLogo";
import { Confetti } from "@/components/Confetti";
import { Header } from "@/components/Header";
import { StatusToggle } from "@/components/StatusToggle";
import { countThisWeek, getGoal, MAX_GOAL, setGoal as keepGoal } from "@/lib/goal";
import { hasApplied, listApplications, removeApplication, setApplicationStatus, type Application, type ApplicationStatus } from "@/lib/storage";

type Tab = "all" | "later" | "applied" | "not_applied";

const EMPTY: Record<Tab, string> = {
  all: "Nothing here yet. When you save a job or click Apply, it shows up here.",
  later: "No saved jobs yet. Tap the heart on a job to keep it for later.",
  applied: "No jobs marked as applied yet. After you finish a company's form, mark the job Applied.",
  not_applied: "No jobs waiting. Jobs you opened but haven't applied to show up here.",
};

export default function ApplicationsPage() {
  const [apps, setApps] = useState<Application[] | null>(null);
  const [tab, setTab] = useState<Tab>("all");
  const [goal, setGoal] = useState(5);
  const [party, setParty] = useState(false); // the weekly goal was just reached

  useEffect(() => {
    listApplications().then((list) => {
      setGoal(getGoal());
      setApps(list);
    });
  }, []);

  const endParty = useCallback(() => setParty(false), []);

  function show(app: Application, status: ApplicationStatus) {
    const list = (apps ?? []).map((a) => (a.job_id === app.job_id ? { ...a, status, applied_at: new Date().toISOString() } : a));
    setApps(list);
    if (status === "applied" && sentThisWeek(list) === goal) setParty(true);
  }

  function mark(app: Application, applied: boolean) {
    const status = applied ? "applied" : "saved";
    setApplicationStatus(app, status);
    show(app, status);
  }

  function changeGoal(next: number) {
    keepGoal(next);
    setGoal(next);
  }

  function remove(app: Application) {
    removeApplication(app.job_id);
    setApps((list) => list && list.filter((a) => a.job_id !== app.job_id));
  }

  const applied = (apps ?? []).filter((a) => hasApplied(a.status));
  const later = (apps ?? []).filter((a) => a.status === "later");
  const notApplied = (apps ?? []).filter((a) => a.status === "saved");
  const shown = tab === "applied" ? applied : tab === "not_applied" ? notApplied : tab === "later" ? later : (apps ?? []);
  const tabs: { key: Tab; label: string; count: number }[] = [
    { key: "all", label: "All", count: apps?.length ?? 0 },
    { key: "later", label: "♥ Saved", count: later.length },
    { key: "applied", label: "Applied", count: applied.length },
    { key: "not_applied", label: "Not applied", count: notApplied.length },
  ];

  return (
    <>
      <Header />
      <main className="mx-auto flex max-w-[900px] flex-col gap-4 p-6">
        <h1 className="rise py-3 text-center font-display text-[30px] font-semibold leading-tight sm:text-[36px]">Your applications</h1>
        {apps === null ? (
          <p className="text-muted">Loading…</p>
        ) : (
          <>
            <WeeklyGoal done={sentThisWeek(apps)} goal={goal} onChange={changeGoal} />
            <div className="flex flex-wrap justify-center gap-2">
              {tabs.map((t) => (
                <button
                  key={t.key}
                  aria-pressed={tab === t.key}
                  onClick={() => setTab(t.key)}
                  className={`press min-h-10 rounded-full border-2 px-4 text-[13px] font-extrabold ${
                    tab === t.key ? "border-violet bg-lav text-violet-dark" : "border-line bg-card text-soft"
                  }`}
                >
                  {t.label} ({t.count})
                </button>
              ))}
            </div>
            {shown.length === 0 && (
              <div className="glow-card rounded-3xl bg-card p-6 text-center text-muted">
                {EMPTY[tab]}{" "}
                <Link href="/jobs" className="font-extrabold">Find jobs →</Link>
              </div>
            )}
          </>
        )}
        {shown.map((a) => (
          <article key={a.job_id} className="app-card rise flex flex-wrap items-center justify-between gap-3 rounded-3xl bg-card p-5 shadow-[0_6px_24px_rgba(106,75,239,.07)]">
            <CompanyLogo company={a.company || "?"} />
            <div className="min-w-0 flex-[1_1_200px]">
              <p className="font-extrabold">{a.title}</p>
              <p className="text-[13px] text-muted">
                {a.company} · {hasApplied(a.status) ? "applied" : a.status === "later" ? "saved" : "opened"} {new Date(a.applied_at).toLocaleDateString()}
              </p>
              <div className="mt-1.5 flex gap-4 text-[13px] font-bold">
                {a.url && (
                  <a href={a.url} target="_blank" rel="noopener noreferrer" className="text-link underline">
                    Open posting
                  </a>
                )}
                <button onClick={() => remove(a)} aria-label={`Remove ${a.title} at ${a.company}`} className="text-muted underline hover:text-ink">
                  Remove
                </button>
              </div>
            </div>
            {a.status === "later" ? (
              <ApplyButton job={{ ...a, id: a.job_id }} status={a.status} onStatus={(s) => show(a, s)} />
            ) : (
              <StatusToggle applied={hasApplied(a.status)} onChange={(v) => mark(a, v)} label={`Did you apply to ${a.title} at ${a.company}?`} />
            )}
          </article>
        ))}
      </main>
      {party && <Confetti big onDone={endParty} />}
    </>
  );
}

const sentThisWeek = (apps: Application[]) => countThisWeek(apps.filter((a) => hasApplied(a.status)).map((a) => a.applied_at));

function WeeklyGoal({ done, goal, onChange }: { done: number; goal: number; onChange: (goal: number) => void }) {
  const reached = done >= goal;
  const step = "press grid h-11 w-11 place-items-center rounded-full bg-lav text-xl font-bold text-violet-dark disabled:opacity-40";
  return (
    <section className="glow-card flex flex-wrap items-center gap-5 rounded-3xl bg-card p-5" aria-label="Weekly goal">
      <div
        className="grid h-[76px] w-[76px] shrink-0 place-items-center rounded-full"
        style={{ background: `conic-gradient(${reached ? "#3CC9A0" : "#6A4BEF"} ${Math.min(1, done / goal) * 360}deg, var(--color-lav) 0deg)` }}
        aria-hidden="true"
      >
        <span className="grid h-[60px] w-[60px] place-items-center rounded-full bg-card font-display text-xl font-bold">{reached ? "🎉" : done}</span>
      </div>
      <div className="min-w-0 flex-[1_1_200px]">
        <p className="font-display text-lg font-semibold">{done} of {goal} applications this week</p>
        <p className="text-sm text-muted">
          {reached ? "You reached your goal. Great work!" : `${goal - done} more to reach your goal. The week starts on Monday.`}
        </p>
      </div>
      <div className="flex items-center gap-2.5">
        <span className="text-[13px] font-bold text-muted">Goal</span>
        <button className={step} onClick={() => onChange(goal - 1)} disabled={goal <= 1} aria-label="Lower the weekly goal">−</button>
        <span className="w-6 text-center font-bold" aria-live="polite">{goal}</span>
        <button className={step} onClick={() => onChange(goal + 1)} disabled={goal >= MAX_GOAL} aria-label="Raise the weekly goal">+</button>
      </div>
    </section>
  );
}
