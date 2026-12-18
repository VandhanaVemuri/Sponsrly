"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { CompanyLogo } from "@/components/CompanyLogo";
import { Header } from "@/components/Header";
import { analyze, getJob, type Analysis, type Job } from "@/lib/api";
import { setResumeText } from "@/lib/storage";

export default function AnalyzePage() {
  const [file, setFile] = useState<File | null>(null);
  const [jd, setJd] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<Analysis | null>(null);
  const [job, setJob] = useState<Job | null>(null); // the job behind "Tailor my resume"
  const [jobProblem, setJobProblem] = useState(false);
  const filledFor = useRef<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const resultsRef = useRef<HTMLDivElement>(null);

  // Came from a job (?job=...): bring its description along, so there's nothing to paste.
  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("job");
    if (!id || filledFor.current === id) return; // already here: keep what the student changed
    let cancelled = false;
    getJob(id)
      .then((j) => {
        if (cancelled) return;
        filledFor.current = id;
        setJob(j);
        setJd(j.description ?? "");
        setJobProblem(false);
        setResult(null);
        setError(null);
      })
      .catch(() => {
        if (cancelled) return;
        setJob(null);
        setJobProblem(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  function otherJob() {
    filledFor.current = null;
    window.history.replaceState(null, "", "/analyze");
    setJob(null);
    setJd("");
    setResult(null);
  }

  async function run(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return setError("Choose your resume file first");
    if (jd.trim().length < 50) return setError("Paste the full job description (at least a few lines)");
    setError(null);
    setBusy(true);
    try {
      const r = await analyze(file, jd);
      setResult(r);
      setResumeText(r.resume_text);
      setTimeout(() => resultsRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Header />
      <main className="mx-auto flex max-w-[1200px] flex-col gap-5 p-6">
        <div className="rise py-3 text-center">
          <h1 className="font-display text-[30px] font-semibold leading-tight sm:text-[36px]">Resume match</h1>
          <p className="mx-auto mt-2 max-w-[640px] text-[16px] text-muted">Upload your resume and paste a job description. You&apos;ll get a match score, an ATS check and a visa check.</p>
        </div>

        <form onSubmit={run} className="rise glow-card flex flex-col gap-4 rounded-3xl bg-card p-6 shadow-[0_6px_24px_rgba(106,75,239,.07)]" style={{ animationDelay: "80ms" }}>
          {job && (
            <div className="flex flex-wrap items-center gap-3.5 rounded-[22px] bg-lav p-4">
              <CompanyLogo company={job.company} />
              <div className="min-w-0 flex-[1_1_200px]">
                <p className="text-[13px] font-bold text-violet-dark">Matching your resume to</p>
                <p className="font-extrabold">{job.title}</p>
                <p className="text-[13px] text-muted">{job.company}</p>
              </div>
              <button type="button" onClick={otherJob} className="min-h-11 px-2 text-sm font-bold text-link underline">
                Use a different job
              </button>
            </div>
          )}
          {jobProblem && !job && (
            <p role="alert" className="rounded-[18px] bg-pink-soft p-4 text-sm font-bold text-pink-ink">
              Could not load that job. You can paste its description below instead.
            </p>
          )}
          <div
            onClick={() => inputRef.current?.click()}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              const f = e.dataTransfer.files?.[0];
              if (f) setFile(f);
            }}
            className="lift flex cursor-pointer flex-col items-center justify-center gap-2 rounded-[22px] border-2 border-dashed border-ring bg-lav-2 px-6 py-8 text-center"
          >
            <span className="float text-3xl" aria-hidden="true">📄</span>
            <p className="font-extrabold">{file ? file.name : "Drop your resume here, or click to choose"}</p>
            <p className="text-xs text-muted">PDF, DOCX or TXT · up to 5 MB</p>
            <input
              ref={inputRef}
              type="file"
              accept=".pdf,.docx,.txt"
              className="sr-only"
              aria-label="Resume file"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </div>
          <label className="flex flex-col gap-1.5 text-[13px] font-extrabold text-soft">
            Job description
            <textarea
              value={jd}
              onChange={(e) => setJd(e.target.value)}
              rows={8}
              placeholder="Paste the whole job post, including requirements…"
              className="rounded-[18px] bg-lav-2 p-4 text-[15px] font-normal text-ink outline-none focus:ring-[3px] focus:ring-ring"
            />
          </label>
          {error && <p className="text-sm font-extrabold text-danger">{error}</p>}
          <button disabled={busy} className="press min-h-[54px] self-start rounded-full bg-violet px-8 text-base font-extrabold text-white disabled:opacity-60">
            {busy ? "Analyzing…" : "Analyze my resume"}
          </button>
        </form>

        {result && (
          <div ref={resultsRef} className="flex scroll-mt-24 flex-col gap-5">
            <Results r={result} />
          </div>
        )}
      </main>
    </>
  );
}

function Results({ r }: { r: Analysis }) {
  const m = r.match;
  const found = m.skills.filter((s) => s.status === "found");
  const partial = m.skills.filter((s) => s.status === "partial");
  const missing = m.skills.filter((s) => s.status === "missing");
  const sp = r.sponsorship;

  return (
    <>
      {sp.status === "blocked" && (
        <div className="pop rounded-3xl bg-pink-soft p-5">
          <p className="font-extrabold text-pink-ink">Heads up: this job looks closed to visa holders</p>
          {sp.evidence.map((e) => (
            <p key={e} className="mt-1 text-sm text-soft">&ldquo;{e}&rdquo;</p>
          ))}
        </div>
      )}

      <div className="flex flex-wrap gap-5">
        <section className="rise glow-card flex flex-[1_1_340px] flex-col gap-4 rounded-3xl bg-card p-6 shadow-[0_6px_24px_rgba(106,75,239,.07)]">
          <h2 className="font-display text-xl font-semibold text-link">Match score</h2>
          <div className="flex items-center gap-5">
            <div
              className="flex h-32 w-32 shrink-0 items-center justify-center rounded-full"
              style={{ background: `conic-gradient(#6A4BEF ${m.score * 3.6}deg, var(--color-lav) 0deg)` }}
            >
              <div className="flex h-[104px] w-[104px] flex-col items-center justify-center rounded-full bg-card">
                <span className="font-display text-[34px] font-bold">{m.score}%</span>
                <span className="text-xs text-muted">{m.label}</span>
              </div>
            </div>
            <p className="text-sm leading-relaxed text-soft">{m.summary}</p>
          </div>
          {[
            ["Keyword coverage", m.breakdown.keywords],
            ["Text similarity", m.breakdown.similarity],
            ["Requirements (degree, years)", m.breakdown.requirements],
          ].map(([label, v]) => (
            <div key={label as string}>
              <div className="mb-1.5 flex justify-between text-[13px]">
                <span>{label}</span>
                <span className="font-extrabold">{v}%</span>
              </div>
              <div className="h-2.5 rounded-full bg-lav">
                <div className="h-2.5 rounded-full bg-violet transition-[width] duration-700" style={{ width: `${v}%` }} />
              </div>
            </div>
          ))}
        </section>

        <section className="rise glow-card flex flex-[2_1_480px] flex-col gap-4 rounded-3xl bg-card p-6 shadow-[0_6px_24px_rgba(106,75,239,.07)]" style={{ animationDelay: "80ms" }}>
          <h2 className="font-display text-xl font-semibold text-link">Skills from the job description</h2>
          <SkillGroup title={`✓ Found in your resume (${found.length})`} tone="text-mint-ink" chip="bg-mint-soft text-mint-ink" items={found.map((s) => s.skill)} />
          <SkillGroup title={`~ Partly there (${partial.length})`} tone="text-sun-ink" chip="bg-sun-soft text-sun-ink"
            items={partial.map((s) => `${s.skill} — ${s.note}`)} />
          <SkillGroup title={`✕ Missing (${missing.length})`} tone="text-pink-ink" chip="bg-pink-soft text-pink-ink"
            items={missing.map((s) => `${s.skill} · ${s.required ? "required" : "nice to have"}`)} />
          <p className="rounded-2xl bg-lav-2 p-3.5 text-[13px] leading-relaxed text-soft">
            Only add a missing skill if you really have it. For real gaps, a small project is the honest way to close them.
          </p>
        </section>
      </div>

      <section className="rise glow-card flex flex-col gap-3.5 rounded-3xl bg-card p-6 shadow-[0_6px_24px_rgba(106,75,239,.07)]">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="font-display text-xl font-semibold text-link">ATS check</h2>
          <span className="text-sm">
            <strong className="font-display text-[22px]">{r.ats.score}</strong> / 100 · {r.ats.passed} passed, {r.ats.warnings} warnings, {r.ats.issues} issues
          </span>
        </div>
        <div className="grid grid-cols-[repeat(auto-fill,minmax(320px,1fr))] gap-2.5 text-sm">
          {r.ats.checks.map((c) => (
            <div
              key={c.id}
              className={`flex gap-2.5 rounded-2xl p-3 ${c.status === "pass" ? "bg-mint-soft/50" : c.status === "warn" ? "bg-sun-soft/60" : "bg-pink-soft/70"}`}
            >
              <span className={`font-extrabold ${c.status === "pass" ? "text-mint-ink" : c.status === "warn" ? "text-sun-ink" : "text-pink-ink"}`}>
                {c.status === "pass" ? "✓" : c.status === "warn" ? "!" : "✕"}
              </span>
              <span>
                {c.message}
                {c.fix && <span className="mt-0.5 block text-xs text-muted">{c.fix}</span>}
              </span>
            </div>
          ))}
        </div>
      </section>

      <Link href="/jobs" className="press self-start rounded-full bg-violet px-7 py-4 font-extrabold text-white no-underline">
        See jobs ranked by this resume →
      </Link>
    </>
  );
}

function SkillGroup({ title, tone, chip, items }: { title: string; tone: string; chip: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <div>
      <p className={`mb-2 text-[13px] font-extrabold ${tone}`}>{title}</p>
      <div className="flex flex-wrap gap-2 text-[13px]">
        {items.map((i) => (
          <span key={i} className={`rounded-full px-3 py-1.5 ${chip}`}>{i}</span>
        ))}
      </div>
    </div>
  );
}
