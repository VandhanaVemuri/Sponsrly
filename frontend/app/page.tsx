"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Backdrop, CountUp, Dance, LandShell, Reveal, Tilt } from "@/components/Land";
import { MenuPage } from "@/components/MenuPage";
import { searchJobs, type Job } from "@/lib/api";
import { INTERVIEW_READY } from "@/lib/features";
import { supabase } from "@/lib/supabase";

// Shown until the real jobs load (or if the server can't be reached).
const SAMPLE: Pick<Job, "id" | "title" | "company" | "location" | "h1b">[] = [
  { id: "1", title: "Software Engineer, New Grad", company: "Stripe", location: "Seattle, WA", h1b: null },
  { id: "2", title: "Data Analyst", company: "Okta", location: "Remote, US", h1b: null },
  { id: "3", title: "Machine Learning Engineer", company: "Databricks", location: "San Francisco, CA", h1b: null },
];

const FEATURES = [
  { icon: "🛂", title: "Visa-friendly job search", text: "Filter by F-1 CPT, OPT, STEM OPT, H-1B or green card. Jobs that say no to sponsorship stay out.", href: "/jobs", cta: "Search jobs" },
  { icon: "📊", title: "H-1B and green card history", text: "See how many visas each company got approved, year by year, from government records.", href: "/jobs", cta: "See companies" },
  { icon: "🎯", title: "Resume match and ATS check", text: "Upload your resume to get a match score for every job, and fix what applicant systems can't read.", href: "/analyze", cta: "Check my resume" },
  { icon: "🎙️", title: "Mock interview with Ava", text: INTERVIEW_READY
    ? "An AI interviewer asks about you, follows up on your answers, then gives you a score and tips."
    : "An AI interviewer will ask about you, follow up on your answers, then give you a score and tips.", href: "/interview", cta: INTERVIEW_READY ? "Practice now" : "Coming soon" },
  { icon: "⏳", title: "OPT day tracker", text: "Count your unemployment days the way the rules do, so you always know how many you have left.", href: "/opt", cta: "Track my days" },
  { icon: "✅", title: "Application tracker", text: "Mark jobs as applied and keep every application in one list, on every device.", href: "/applications", cta: "My applications" },
];

// Small labels floating around the headline. The lower two need a wide screen.
const BADGES = [
  { text: "F-1 OPT", at: "hidden sm:block left-[5%] top-[70px]", delay: "0s" },
  { text: "H-1B", at: "hidden sm:block right-[6%] top-[84px]", delay: "-1.6s" },
  { text: "STEM OPT", at: "hidden xl:block left-[7%] top-[330px]", delay: "-2.4s" },
  { text: "Green card", at: "hidden xl:block right-[7%] top-[350px]", delay: "-3.4s" },
];

const STEPS = [
  ["Search", "Pick your visa type and find roles from companies that sponsor."],
  ["Prepare", INTERVIEW_READY ? "Match your resume to the job and practice the interview with Ava." : "Match your resume to the job and fix what applicant systems can't read."],
  ["Apply", "Apply on the company's site and track everything in one place."],
];

export default function HomePage() {
  const [loggedIn, setLoggedIn] = useState(false);
  const [jobs, setJobs] = useState(SAMPLE);
  const [total, setTotal] = useState<number | null>(null);

  useEffect(() => {
    supabase?.auth.getSession().then(({ data }) => setLoggedIn(!!data.session));
    searchJobs({ visa: "h1b" })
      .then((page) => setTotal(page.total))
      .catch(() => {});
    // The preview shows real, new jobs a student could apply to.
    searchJobs({ visa: "h1b", level: ["entry", "internship"] })
      .then((page) => {
        const picked = page.jobs.filter((j, i, all) => all.findIndex((k) => k.company === j.company) === i).slice(0, 8);
        if (picked.length >= 3) setJobs(picked);
      })
      .catch(() => {});
  }, []);

  const start = loggedIn ? { href: "/jobs", label: "Go to my jobs" } : { href: "/login?new=1", label: "Get started" };

  return (
    <LandShell
      nav={
        <>
          <nav className="ml-4 hidden items-center gap-6 text-sm font-bold text-[var(--l-muted)] md:flex">
            <a href="#features" className="hover:text-[var(--l-text)]">Features</a>
            <a href="#how" className="hover:text-[var(--l-text)]">How it works</a>
            <Link href="/jobs" className="hover:text-[var(--l-text)]">Browse jobs</Link>
          </nav>
          <div className="ml-auto flex items-center gap-2.5">
            <MenuPage loggedIn={loggedIn} />
            {!loggedIn && (
              <Link href="/login" className="hidden min-h-11 items-center px-3 text-sm font-extrabold text-[var(--l-text)] no-underline sm:flex">
                Log in
              </Link>
            )}
            <Link href={start.href} className="press flex min-h-11 items-center whitespace-nowrap rounded-[14px] bg-violet px-4 text-sm sm:px-5 font-extrabold text-white no-underline">
              {loggedIn ? "Open Sponsrly" : "Get started"}
            </Link>
          </div>
        </>
      }
    >
      {/* ---------- hero ---------- */}
      <section className="relative">
        <Backdrop />
        {BADGES.map((b) => (
          <span key={b.text} className={`badge-float pointer-events-none absolute z-10 rounded-full border border-[var(--l-line)] bg-[var(--l-panel)] px-3.5 py-1.5 text-xs font-extrabold text-[var(--l-text)] ${b.at}`} style={{ animationDelay: b.delay }} aria-hidden="true">
            <span className="text-mint">✓</span> {b.text}
          </span>
        ))}
        <div className="relative mx-auto flex max-w-[1180px] flex-col items-center px-5 pb-10 pt-16 text-center sm:px-8 sm:pt-24">
          <p className="rise mb-6 inline-flex items-center gap-2 rounded-full border border-[var(--l-line)] bg-[var(--l-panel)] px-4 py-1.5 text-[13px] font-bold text-[var(--l-muted)]">
            <span className="h-2 w-2 rounded-full bg-mint" />
            Built for F-1 students in the US
          </p>
          <h1 className="rise max-w-[900px] font-display text-[40px] font-semibold leading-[1.04] tracking-tight sm:text-[68px] lg:text-[80px]" style={{ animationDelay: "60ms" }}>
            Find jobs that will{" "}
            <span className="land-hl bg-clip-text text-transparent">sponsor your visa</span>
          </h1>
          <p className="rise mt-6 max-w-[640px] text-[17px] leading-relaxed text-[var(--l-muted)] sm:text-[19px]" style={{ animationDelay: "120ms" }}>
            Sponsrly shows you <b className="text-[var(--l-text)]">visa-friendly jobs</b>, each company&apos;s{" "}
            <b className="text-[var(--l-text)]">H-1B history</b>, a resume match score and a{" "}
            <b className="text-[var(--l-text)]">{INTERVIEW_READY ? "mock interview" : "day tracker for OPT"}</b>, all in one place.
          </p>
          <div className="rise mt-9 flex flex-wrap items-center justify-center gap-3" style={{ animationDelay: "180ms" }}>
            <Link href={start.href} className="press cta-breathe flex min-h-14 items-center rounded-[16px] bg-violet px-8 text-[17px] font-extrabold text-white no-underline shadow-[0_10px_40px_rgba(106,75,239,.45)]">
              {start.label}
            </Link>
            {!loggedIn && <Link href="/jobs" className="flex min-h-14 items-center px-4 text-[16px] font-extrabold text-[var(--l-accent)] no-underline hover:underline">
              Browse jobs without an account →
            </Link>}
          </div>
          {total !== null && (
            <p className="rise mt-5 text-[13px] font-bold text-[var(--l-muted)]">
              <CountUp to={total} className="tabular-nums text-[var(--l-text)]" /> open jobs at companies that have sponsored H-1B visas
            </p>
          )}

          {/* ---------- app preview ---------- */}
          <div className="relative mt-14 w-full max-w-[980px]">
            <div className="land-glow absolute -inset-x-10 -inset-y-16" aria-hidden="true" />
            <Tilt>
            <div className="rise relative overflow-hidden rounded-[22px] border border-[var(--l-line)] bg-[var(--l-panel)] text-left shadow-[0_30px_100px_rgba(0,0,0,.45)]" style={{ animationDelay: "240ms" }}>
              <div className="flex items-center gap-2 border-b border-[var(--l-line)] px-4 py-3">
                <span className="h-3 w-3 rounded-full bg-[#ff5f57]" />
                <span className="h-3 w-3 rounded-full bg-[#febc2e]" />
                <span className="h-3 w-3 rounded-full bg-[#28c840]" />
                <span className="mx-auto rounded-lg bg-[var(--l-panel-2)] px-10 py-1 text-xs text-[var(--l-muted)]">Sponsrly · Jobs</span>
              </div>
              <div className="grid grid-cols-1 gap-4 p-3 sm:p-5 md:grid-cols-[220px_minmax(0,1fr)]">
                <div className="hidden flex-col gap-2 md:flex" aria-hidden="true">
                  <p className="text-xs font-extrabold uppercase tracking-wider text-[var(--l-muted)]">Visa-friendly for</p>
                  {["F-1 CPT", "F-1 OPT", "STEM OPT", "H-1B", "Green card"].map((v) => (
                    <span key={v} className={`rounded-xl px-3 py-2 text-sm font-bold ${v === "H-1B" ? "bg-violet text-white" : "bg-[var(--l-panel-2)] text-[var(--l-muted)]"}`}>
                      {v === "H-1B" && "✓ "}
                      {v}
                    </span>
                  ))}
                </div>
                <JobFeed jobs={jobs} />
              </div>
            </div>
            </Tilt>
          </div>
        </div>
      </section>

      {/* ---------- features ---------- */}
      <section id="features" className="mx-auto max-w-[1180px] scroll-mt-24 px-5 py-20 sm:px-8">
        <Reveal className="mx-auto max-w-[760px] text-center">
          <h2 className="font-display text-[36px] font-semibold leading-tight sm:text-[52px]">Everything you need to get hired on a student visa</h2>
          <p className="mt-4 text-[17px] text-[var(--l-muted)]">From the first search to the interview, without guessing which companies sponsor.</p>
        </Reveal>
        <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f, i) => (
            <Reveal key={f.title} delay={(i % 3) * 90}>
              <Dance>
              <article className="feat-card relative flex h-full flex-col items-center gap-3 overflow-hidden rounded-[22px] border border-[var(--l-line)] bg-[var(--l-panel)] p-7 text-center">
                <span className="feat-glow pointer-events-none absolute inset-0" aria-hidden="true" />
                <span className="feat-icon relative grid h-12 w-12 place-items-center rounded-[14px] bg-white text-2xl shadow-sm" aria-hidden="true">
                  {f.icon}
                </span>
                <h3 className="font-display text-xl font-semibold">{f.title}</h3>
                <p className="flex-1 text-[15px] leading-relaxed text-[var(--l-muted)]">{f.text}</p>
                <Link href={f.href} className="land-gradient press mt-2 flex min-h-12 w-full items-center justify-center rounded-[14px] text-sm font-extrabold no-underline">
                  {f.cta}
                </Link>
              </article>
              </Dance>
            </Reveal>
          ))}
        </div>
      </section>

      {/* ---------- how it works ---------- */}
      <section id="how" className="mx-auto max-w-[1180px] scroll-mt-24 px-5 pb-20 sm:px-8">
        <Reveal className="text-center">
          <h2 className="font-display text-[36px] font-semibold sm:text-[52px]">How it works</h2>
        </Reveal>
        <ol className="mt-12 grid gap-5 md:grid-cols-3">
          {STEPS.map(([title, text], i) => (
            <Reveal as="li" key={title} delay={i * 110}>
              <Dance>
              <div className="spin-card step-pulse relative flex h-full flex-col gap-3 overflow-hidden rounded-[22px] border border-[var(--l-line)] bg-[var(--l-panel)] p-7" style={{ animationDelay: `${i * 1.2}s` }}>
                <span className="feat-glow pointer-events-none absolute inset-0" aria-hidden="true" />
                <span className="feat-num font-display text-[44px] font-semibold leading-none text-[var(--l-accent)]">{i + 1}</span>
                <h3 className="font-display text-2xl font-semibold">{title}</h3>
                <p className="text-[15px] leading-relaxed text-[var(--l-muted)]">{text}</p>
              </div>
              </Dance>
            </Reveal>
          ))}
        </ol>
      </section>

      {/* ---------- last call ---------- */}
      <section className="mx-auto max-w-[1180px] px-5 pb-24 sm:px-8">
        <Reveal>
          <Dance>
          <div className="glow-only relative overflow-hidden rounded-[28px] border border-[var(--l-line)] bg-[var(--l-panel)] px-6 py-16 text-center">
            <div className="land-glow absolute inset-x-0 -top-24 h-64" aria-hidden="true" />
            <span className="feat-glow pointer-events-none absolute inset-0" aria-hidden="true" />
            <h2 className="relative font-display text-[34px] font-semibold leading-tight sm:text-[48px]">Your visa shouldn&apos;t limit your career</h2>
            <p className="relative mx-auto mt-4 max-w-[560px] text-[17px] text-[var(--l-muted)]">Make an account in under a minute and start applying today.</p>
            <Link href={start.href} className="press cta-breathe relative mt-8 inline-flex min-h-14 items-center rounded-[16px] bg-violet px-8 text-[17px] font-extrabold text-white no-underline shadow-[0_10px_40px_rgba(106,75,239,.45)]">
              {start.label}
            </Link>
          </div>
          </Dance>
        </Reveal>
      </section>
    </LandShell>
  );
}

type PreviewJob = (typeof SAMPLE)[number];

/** The job list in the preview window: it scrolls slowly on its own, stops while you point at or touch it,
 * and the card under your finger zooms in a little. */
function JobFeed({ jobs }: { jobs: PreviewJob[] }) {
  const loop = jobs.length > 3; // with only 3 there is nothing more to scroll to
  const shown = loop ? [...jobs, ...jobs] : jobs; // twice, so the end joins the start without a jump
  return (
    <div className="feed relative h-[300px] min-w-0 overflow-hidden [mask-image:linear-gradient(transparent,#000_10%,#000_90%,transparent)]">
      <ul aria-label="New jobs" className={`px-3 pt-3 ${loop ? "feed-track" : ""}`} style={{ animationDuration: `${jobs.length * 3.5}s` }}>
        {shown.map((j, i) => {
          const copy = i >= jobs.length;
          return (
            <li key={`${j.id}-${i}`} className="pb-3" aria-hidden={copy || undefined}>
              <Link
                href="/jobs"
                tabIndex={copy ? -1 : undefined}
                className="job-card flex items-center gap-4 rounded-2xl border border-[var(--l-line)] bg-[var(--l-panel-2)] p-4 text-[var(--l-text)] no-underline"
              >
                <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-white font-display text-lg font-semibold text-[#15121f]">
                  {j.company.slice(0, 1).toUpperCase()}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-extrabold">{j.title}</span>
                  <span className="block truncate text-[13px] text-[var(--l-muted)]">
                    {j.company} · {j.location}
                  </span>
                </span>
                <span className="hidden shrink-0 rounded-full bg-mint-soft px-3 py-1 text-xs font-extrabold text-mint-ink sm:block">
                  {j.h1b ? `H-1B · ${j.h1b.latest_approvals.toLocaleString("en-US")} in FY${String(j.h1b.latest_fiscal_year).slice(2)}` : "H-1B sponsor"}
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
