"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Field, INPUT } from "@/components/Fields";
import { Header } from "@/components/Header";
import { countOpt, dateProblem, daysBetween, localToday, type Opt, type OptCount, type OptJob } from "@/lib/opt";
import { loadOpt, saveOpt, type SavedIn } from "@/lib/optStorage";

const RULES = "https://studyinthestates.dhs.gov/sevis-help-hub/student-records/fm-student-employment/unemployment-counter";

const nice = (date: string) =>
  new Date(`${date}T00:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
const days = (n: number) => `${n} ${n === 1 ? "day" : "days"}`;

type Loaded = { opt: Opt | null; savedIn: SavedIn; today: string };

export default function OptPage() {
  const [data, setData] = useState<Loaded | null>(null);
  const [editDates, setEditDates] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleted, setDeleted] = useState<SavedIn | null>(null); // where it was deleted, for the message
  const [editJob, setEditJob] = useState<string | null>(null); // a job's id, or "new"

  useEffect(() => {
    loadOpt()
      .catch(() => ({ opt: null, savedIn: "browser" as const }))
      .then((saved) => setData({ ...saved, today: localToday() }));
    // A page left open overnight has to count the new day too.
    const onShow = () => setData((d) => (d && d.today !== localToday() ? { ...d, today: localToday() } : d));
    document.addEventListener("visibilitychange", onShow);
    return () => document.removeEventListener("visibilitychange", onShow);
  }, []);

  function change(opt: Opt | null) {
    setData((d) => d && { ...d, opt });
    setEditDates(false);
    setEditJob(null);
    setConfirmDelete(false);
    setDeleted(null);
    saveOpt(opt)
      .then((savedIn) => {
        setData((d) => d && { ...d, savedIn });
        if (!opt) setDeleted(savedIn);
      })
      .catch(() => setData((d) => d && { ...d, savedIn: "browser" }));
  }

  const opt = data?.opt ?? null;

  function saveJob(job: OptJob) {
    if (!opt) return;
    const others = opt.jobs.filter((j) => j.id !== job.id);
    change({ ...opt, jobs: [...others, job].sort((a, b) => b.start.localeCompare(a.start)) });
  }

  return (
    <>
      <Header />
      <main className="mx-auto flex max-w-[720px] flex-col gap-4 p-6">
        <div className="rise py-3 text-center">
          <h1 className="font-display text-[30px] font-semibold leading-tight sm:text-[36px]">OPT tracker</h1>
          <p className="mt-2 text-[16px] text-muted">
            OPT allows 90 days without a job, or 150 in total with the STEM extension. See how many you have left.
          </p>
        </div>

        {!data && <p className="text-muted">Loading…</p>}

        {data && opt && <Result count={countOpt(opt, data.today)} opt={opt} today={data.today} />}

        {data && (
          <Card title="Your OPT dates">
            {opt && !editDates ? (
              <div className="flex flex-wrap items-center justify-between gap-3">
                <p className="text-sm text-soft">
                  <strong className="text-ink">{nice(opt.start)}</strong> to{" "}
                  <strong className="text-ink">{opt.end ? nice(opt.end) : "no end date yet"}</strong>
                  <span className="block">{opt.stem ? "With the STEM extension (150 days)" : "Without the STEM extension (90 days)"}</span>
                </p>
                <div className="flex flex-wrap items-center gap-1">
                  <SmallButton onClick={() => { setEditDates(true); setConfirmDelete(false); }}>Edit dates</SmallButton>
                  <TextButton label="Delete my OPT dates" onClick={() => setConfirmDelete(true)}>Delete</TextButton>
                </div>
                {confirmDelete && (
                  <div role="alert" className="flex w-full flex-col gap-3 rounded-[18px] bg-pink-soft p-4 text-sm font-bold text-pink-ink">
                    Delete your OPT dates{opt.jobs.length > 0 && " and the jobs you added here"}? You can&apos;t undo this.
                    <div className="flex flex-wrap items-center gap-3">
                      <button onClick={() => change(null)} className="press min-h-11 rounded-full bg-card px-5 font-extrabold text-pink-ink">
                        Yes, delete
                      </button>
                      <button onClick={() => setConfirmDelete(false)} className="min-h-11 px-2 font-extrabold">Cancel</button>
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <DatesForm opt={opt} onSave={change} onCancel={opt ? () => setEditDates(false) : undefined} />
            )}
          </Card>
        )}

        {data && opt && (
          <Card title="Your jobs on OPT">
            <p className="text-sm text-soft">
              Add each job related to your degree where you work at least 20 hours a week. Those days don&apos;t count as unemployed.
            </p>
            {opt.jobs.map((j) =>
              editJob === j.id ? (
                <JobForm key={j.id} job={j} onSave={saveJob} onCancel={() => setEditJob(null)} />
              ) : (
                <div key={j.id} className="flex flex-wrap items-center justify-between gap-3 rounded-[18px] bg-lav-2 px-[18px] py-3.5">
                  <div className="min-w-0">
                    <p className="break-words font-extrabold">{j.employer}</p>
                    <p className="text-[13px] text-muted">
                      {nice(j.start)} to {j.end ? nice(j.end) : "now"}
                    </p>
                  </div>
                  <div className="flex gap-1">
                    <TextButton label={`Edit ${j.employer}`} onClick={() => setEditJob(j.id)}>Edit</TextButton>
                    <TextButton label={`Remove ${j.employer}`} onClick={() => change({ ...opt, jobs: opt.jobs.filter((x) => x.id !== j.id) })}>
                      Remove
                    </TextButton>
                  </div>
                </div>
              ),
            )}
            {editJob === "new" ? (
              <JobForm onSave={saveJob} onCancel={() => setEditJob(null)} />
            ) : (
              <SmallButton onClick={() => setEditJob("new")}>+ Add a job</SmallButton>
            )}
          </Card>
        )}

        {data && (
          <section className="rise glow-card flex flex-col gap-2 rounded-3xl bg-sun-soft p-6 text-[13px] text-sun-ink">
            <p className="font-extrabold">Check this with your school&apos;s international office (DSO)</p>
            <p>
              This is an estimate from the dates you enter. The official count is in SEVIS, which counts every day without an
              employer on your record, so report each job as soon as you start.{" "}
              <a href={RULES} target="_blank" rel="noreferrer" className="font-extrabold underline">Read the official rules</a>
            </p>
          </section>
        )}

        {data && !opt && deleted && (
          <p role="status" className="px-1 text-[13px] text-muted">
            {deleted === "account" ? "✓ Your OPT dates were deleted." : "Deleted from this browser. If you're logged in, open this page again later to delete them from your account too."}
          </p>
        )}

        {data && opt && (
          <p aria-live="polite" className="px-1 text-[13px] text-muted">
            {data.savedIn === "account" ? "✓ Saved to your account." : "Saved in this browser only. "}
            {data.savedIn === "browser" && <Link href="/profile" className="font-extrabold text-link">Check that you&apos;re logged in</Link>}
          </p>
        )}
      </main>
    </>
  );
}

function Result({ count: c, opt, today }: { count: OptCount; opt: Opt; today: string }) {
  const low = c.left <= 30;
  const tone = c.state === "over" || (c.left === 0 && c.state !== "ended") ? "bg-pink-soft text-pink-ink"
    : low && c.state === "counting" ? "bg-sun-soft text-sun-ink" : "bg-lav text-violet-dark";
  const bar = c.left <= 10 ? "bg-pink" : "bg-violet";

  let note: string;
  if (c.state === "over") note = `That's ${days(c.used - c.limit)} more than allowed. Talk to your DSO today.`;
  else if (c.state === "ended") note = `Your OPT ended on ${nice(opt.end!)}, so the count has stopped.`;
  else if (c.state === "not_started") note = `Your OPT starts in ${days(daysBetween(today, opt.start))}. Counting starts that day.`;
  else if (c.left === 0) note = "Today is your last allowed day without a job. Talk to your DSO today.";
  else if (c.employed) note = "You have a job today, so no days are being used.";
  else note = "You don't have a job today, so each day counts, weekends too.";

  return (
    <section aria-live="polite" className={`bright rise flex flex-col gap-3 rounded-[28px] p-7 ${tone}`}>
      <p className="font-display text-[44px] font-semibold leading-none">
        {c.state === "over" ? `${days(c.used - c.limit)} over` : `${days(c.left)} left`}
      </p>
      <div role="img" aria-label={`${c.used} of ${c.limit} days used`} className="h-3 overflow-hidden rounded-full bg-card">
        <div className={`h-full rounded-full ${bar}`} style={{ width: `${Math.min(100, (c.used / c.limit) * 100)}%` }} />
      </div>
      <p className="text-sm font-extrabold">{c.used} of {c.limit} days used, including today</p>
      <p className="text-sm">
        {note}
        {c.reaches && c.state !== "ended" && (
          <> {c.employed || c.state === "not_started" ? "With these dates, you'd" : "If nothing changes, you'll"} use the last allowed day on <strong>{nice(c.reaches)}</strong>.</>
        )}
      </p>
    </section>
  );
}

function DatesForm({ opt, onSave, onCancel }: { opt: Opt | null; onSave: (o: Opt) => void; onCancel?: () => void }) {
  const [start, setStart] = useState(opt?.start ?? "");
  const [end, setEnd] = useState(opt?.end ?? "");
  const [stem, setStem] = useState(opt?.stem ?? false);
  const [problem, setProblem] = useState<string | null>(null);

  return (
    <form
      noValidate
      className="flex flex-col gap-3.5"
      onSubmit={(e) => {
        e.preventDefault();
        const wrong = dateProblem(start, end || null, "OPT");
        setProblem(wrong);
        if (!wrong) onSave({ start, end: end || null, stem, jobs: opt?.jobs ?? [] });
      }}
    >
      <div className="grid gap-3.5 sm:grid-cols-2">
        <Field label="Start date on your EAD card">
          <input type="date" value={start} onChange={(e) => setStart(e.target.value)} className={INPUT} />
        </Field>
        <Field label="End date (optional)">
          <input type="date" value={end} onChange={(e) => setEnd(e.target.value)} className={INPUT} />
        </Field>
      </div>
      <label className="flex min-h-11 items-center gap-3 text-sm font-bold text-soft">
        <input type="checkbox" checked={stem} onChange={(e) => setStem(e.target.checked)} className="h-5 w-5 accent-violet" />
        My STEM OPT extension has started
      </label>
      {stem && <p className="text-[13px] text-muted">Use the start date of your first OPT and the end date of your STEM extension.</p>}
      <FormEnd problem={problem} save={opt ? "Save dates" : "See my days"} onCancel={onCancel} />
    </form>
  );
}

function JobForm({ job, onSave, onCancel }: { job?: OptJob; onSave: (j: OptJob) => void; onCancel: () => void }) {
  const [employer, setEmployer] = useState(job?.employer ?? "");
  const [start, setStart] = useState(job?.start ?? "");
  const [end, setEnd] = useState(job?.end ?? "");
  const [problem, setProblem] = useState<string | null>(null);

  return (
    <form
      noValidate
      className="flex flex-col gap-3.5 rounded-[18px] border-2 border-line p-4"
      onSubmit={(e) => {
        e.preventDefault();
        const wrong = employer.trim() ? dateProblem(start, end || null, "job") : "Enter the company name.";
        setProblem(wrong);
        if (!wrong) onSave({ id: job?.id ?? crypto.randomUUID(), employer: employer.trim(), start, end: end || null });
      }}
    >
      <Field label="Company">
        <input value={employer} maxLength={100} onChange={(e) => setEmployer(e.target.value)} className={INPUT} />
      </Field>
      <div className="grid gap-3.5 sm:grid-cols-2">
        <Field label="First day">
          <input type="date" value={start} onChange={(e) => setStart(e.target.value)} className={INPUT} />
        </Field>
        <Field label="Last day (empty if you still work there)">
          <input type="date" value={end} onChange={(e) => setEnd(e.target.value)} className={INPUT} />
        </Field>
      </div>
      <FormEnd problem={problem} save="Save job" onCancel={onCancel} />
    </form>
  );
}

function FormEnd({ problem, save, onCancel }: { problem: string | null; save: string; onCancel?: () => void }) {
  return (
    <>
      <p aria-live="polite" className="text-[13px] font-extrabold text-danger empty:hidden">{problem}</p>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className="press min-h-12 rounded-full bg-violet px-7 text-sm font-extrabold text-white">{save}</button>
        {onCancel && (
          <button type="button" onClick={onCancel} className="min-h-11 px-2 text-sm font-extrabold text-muted">Cancel</button>
        )}
      </div>
    </>
  );
}

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="rise glow-card flex flex-col gap-4 rounded-3xl bg-card p-6 shadow-[0_6px_24px_rgba(106,75,239,.07)]">
      <h2 className="font-display text-xl font-semibold text-link">{title}</h2>
      {children}
    </section>
  );
}

function SmallButton({ onClick, children }: { onClick: () => void; children: React.ReactNode }) {
  return (
    <button onClick={onClick} className="press min-h-11 self-start rounded-full bg-lav px-5 text-sm font-extrabold text-violet-dark">
      {children}
    </button>
  );
}

function TextButton({ label, onClick, children }: { label: string; onClick: () => void; children: React.ReactNode }) {
  return (
    <button onClick={onClick} aria-label={label} className="min-h-11 px-2.5 text-[13px] font-extrabold text-link">
      {children}
    </button>
  );
}
