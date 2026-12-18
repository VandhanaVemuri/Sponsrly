"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { ApplyButton } from "@/components/ApplyButton";
import { CompanyLogo } from "@/components/CompanyLogo";
import { Confetti } from "@/components/Confetti";
import { Header } from "@/components/Header";
import { SaveButton } from "@/components/SaveButton";
import { Sheet } from "@/components/Sheet";
import { SwipeDeck } from "@/components/SwipeDeck";
import { Toast } from "@/components/Toast";
import { getJob, searchJobs, type H1B, type Job, type Visa } from "@/lib/api";
import { INTERVIEW_READY } from "@/lib/features";
import { countThisWeek, getGoal } from "@/lib/goal";
import {
  getResumeText,
  getSkipped,
  hasApplied,
  listApplications,
  removeApplication,
  setApplicationStatus,
  setSkipped,
  type ApplicationStatus,
} from "@/lib/storage";

const hoursSince = (iso: string) => Math.max(0, (Date.now() - new Date(iso).getTime()) / 3_600_000);
const isNew = (iso: string | null) => !!iso && hoursSince(iso) < 24;

function timeAgo(iso: string | null) {
  if (!iso) return "";
  const hours = Math.floor(hoursSince(iso));
  if (hours < 1) return "Posted less than an hour ago";
  if (hours < 24) return `Posted ${hours} hr ago`;
  const days = Math.floor(hours / 24);
  if (days === 1) return "Posted yesterday";
  if (days < 7) return `Posted ${days} days ago`;
  return `Posted ${Math.floor(days / 7)} wk ago`;
}

/** "FY22", or "part of FY23" when the government file doesn't cover the whole year. */
const fiscalYear = (h: H1B) => `${h.latest_partial ? "part of " : ""}FY${String(h.latest_fiscal_year).slice(2)}`;

// Wide enough for the list and the details side by side (Tailwind's "lg").
const WIDE = "(min-width: 1024px)";

type Filters = { visa: Visa | null; intern: boolean; entry: boolean; remote: boolean; hide_applied: boolean; days: number | null };

const NO_FILTERS: Filters = { visa: null, intern: false, entry: false, remote: false, hide_applied: false, days: null };

const VISAS: { visa: Visa; label: string; help: string }[] = [
  { visa: "cpt", label: "F-1 CPT", help: "Internships that don't turn F-1 students away. Your school must approve CPT first." },
  { visa: "opt", label: "F-1 OPT", help: "Jobs you can start on OPT. Some won't sponsor H-1B later, and those have a label." },
  { visa: "stem_opt", label: "STEM OPT", help: "Companies that say they use E-Verify, which STEM OPT requires. Others may use it too, so ask the recruiter." },
  { visa: "h1b", label: "H-1B", help: "Companies that have sponsored H-1B before, without jobs that say no to sponsorship." },
  { visa: "green_card", label: "Green card", help: "Companies that started green cards for workers last year, without jobs that say no to sponsorship." },
];

const POSTED: { days: number | null; label: string }[] = [
  { days: null, label: "Any time" },
  { days: 1, label: "Today" }, // last 24 hours, same as the "New" label on the cards
  { days: 7, label: "Past week" },
  { days: 30, label: "Past month" },
];

const SLOW_MS = 4_000;
const MATCH_RETRY_MS = 20_000;

function searchBody(q: string, f: Filters, appliedIds: string[], resumeText: string | null) {
  return {
    q,
    visa: f.visa,
    sponsor_only: false,
    hide_blocked: false,
    level: [f.intern && "internship", f.entry && "entry"].filter((l) => l !== false),
    remote: f.remote ? true : null,
    resume_text: resumeText,
    posted_within_days: f.days,
    exclude_ids: f.hide_applied ? appliedIds : [],
  };
}

export default function JobsPage() {
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [filters, setFilters] = useState<Filters>({ ...NO_FILTERS, visa: "h1b" });
  // Applied jobs at the time of the search. Kept fixed while loading more, so pages don't shift.
  const [appliedIds, setAppliedIds] = useState<string[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [total, setTotal] = useState(0);
  const [alsoSearched, setAlsoSearched] = useState<string[]>([]);
  const [loadingMore, setLoadingMore] = useState(false);
  const [moreError, setMoreError] = useState(false);
  const searchId = useRef(0); // goes up with every new search, so a late "load more" can be ignored
  const [loading, setLoading] = useState(true);
  const [slow, setSlow] = useState(false); // loading for a while: the free server is probably waking up
  const [matchPending, setMatchPending] = useState(false); // jobs are shown, match scores follow
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Job | null>(null);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [sheetOpen, setSheetOpen] = useState(false); // small screens only
  const [statuses, setStatuses] = useState<Record<string, ApplicationStatus | undefined>>({});
  const [appliedAt, setAppliedAt] = useState<Record<string, string>>({}); // when each job was marked applied
  const [party, setParty] = useState<{ id: number; big: boolean } | null>(null);
  const [swiping, setSwiping] = useState(false);
  const [skipped, setSkippedIds] = useState<string[]>([]);
  const [lastSwipe, setLastSwipe] = useState<{ id: string; keep: boolean } | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const toastTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const [hasResume, setHasResume] = useState(false);

  useEffect(() => {
    listApplications().then((list) => {
      setStatuses(Object.fromEntries(list.map((a) => [a.job_id, a.status])));
      setAppliedAt(Object.fromEntries(list.filter((a) => hasApplied(a.status)).map((a) => [a.job_id, a.applied_at])));
    });
  }, []);

  // The sheet is for small screens: close it when the window becomes wide.
  useEffect(() => {
    const wide = window.matchMedia(WIDE);
    const onChange = () => wide.matches && setSheetOpen(false);
    wide.addEventListener("change", onChange);
    return () => wide.removeEventListener("change", onChange);
  }, []);

  async function pick(job: Job) {
    setSelected(job);
    try {
      const full = await getJob(job.id);
      setSelected((cur) => (cur?.id === job.id ? { ...full, match: job.match } : cur));
    } catch {}
  }

  // Reload whenever the search or filters change. Loading state is set by the
  // handlers that change them, so this effect only updates state after the fetch.
  useEffect(() => {
    let cancelled = false;
    const control = new AbortController();
    let again: ReturnType<typeof setTimeout> | undefined;
    searchId.current += 1;
    const resumeText = getResumeText();
    const search = (first: boolean) => searchJobs(searchBody(query, filters, appliedIds, resumeText), control.signal)
      .then(({ jobs: list, total, also_searched = [], match_pending = false }) => {
        if (cancelled) return;
        if (match_pending) again = setTimeout(() => search(false), MATCH_RETRY_MS);
        if (!first) {
          if (match_pending) return; // still the same jobs without scores
          searchId.current += 1; // the order changes, so ignore a "load more" that is on its way
        }
        setMatchPending(match_pending);
        setTotal(total);
        setAlsoSearched(also_searched);
        setMoreError(false);
        setHasResume(!!resumeText);
        setError(null);
        setJobs(list);
        if (!first) {
          // Scores arrived. Keep the job that is being read, and add its score if we have it.
          const scores = new Map(list.map((j) => [j.id, j.match]));
          setSelected((cur) => cur && { ...cur, match: scores.get(cur.id) });
        } else if (list.length) pick(list[0]);
        else setSelected(null);
      })
      .catch((e) => {
        if (cancelled) return;
        if (first) setError(e instanceof Error ? e.message : "Could not load jobs");
        else setMatchPending(false); // keep the jobs that are on screen
      })
      .finally(() => !cancelled && setLoading(false));
    search(true);
    return () => {
      cancelled = true;
      clearTimeout(again);
      control.abort();
    };
  }, [query, filters, appliedIds]);

  useEffect(() => {
    if (!loading) return;
    const t = setTimeout(() => setSlow(true), SLOW_MS);
    return () => {
      clearTimeout(t);
      setSlow(false);
    };
  }, [loading]);

  function tryAgain() {
    setLoading(true);
    setError(null);
    setAppliedIds(currentAppliedIds()); // a new list, so the search runs again
  }

  async function loadMore() {
    const id = searchId.current;
    setLoadingMore(true);
    setMoreError(false);
    try {
      const next = await searchJobs({ ...searchBody(query, filters, appliedIds, getResumeText()), offset: jobs.length });
      if (id !== searchId.current) return;
      setTotal(next.total);
      setJobs((cur) => {
        const seen = new Set(cur.map((j) => j.id));
        return [...cur, ...next.jobs.filter((j) => !seen.has(j.id))];
      });
    } catch {
      if (id === searchId.current) setMoreError(true);
    } finally {
      setLoadingMore(false);
    }
  }

  function showDetails(job: Job) {
    pick(job);
    if (!window.matchMedia(WIDE).matches) setSheetOpen(true);
  }

  const endParty = useCallback(() => setParty(null), []);

  function say(text: string) {
    setToast(text);
    clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToast(null), 4000);
  }

  function updateStatus(job: Job, status: ApplicationStatus | undefined) {
    const before = statuses[job.id];
    setStatuses((s) => ({ ...s, [job.id]: status }));
    if (!status) return say("Removed from your saved jobs.");
    if (status === "later") return say("Saved for later. You can see it in Applications.");
    if (!before || before === "later") return say(`Opening ${job.company}'s careers page. When you're done, come back and mark it Applied.`);

    const times = { ...appliedAt };
    delete times[job.id];
    if (status === "applied") times[job.id] = new Date().toISOString();
    setAppliedAt(times);
    if (status !== "applied") return say("Marked as not applied.");

    const done = countThisWeek(Object.values(times));
    const goal = getGoal();
    setParty({ id: Date.now(), big: done === goal });
    if (done === goal) say(`You did it! ${done} of ${goal} applications this week.`);
    else if (done < goal) say(`Nice! ${done} of ${goal} applications this week.`);
    else say(`Nice! ${done} applications this week, past your goal of ${goal}.`);
  }

  const toDecide = jobs.filter((j) => !statuses[j.id] && !skipped.includes(j.id));

  function openSwipe() {
    setSkippedIds(getSkipped());
    setLastSwipe(null);
    setSwiping(true);
  }

  function skip(ids: string[]) {
    setSkippedIds(ids);
    setSkipped(ids);
  }

  function decide(job: Job, keep: boolean) {
    if (keep) {
      setApplicationStatus({ job_id: job.id, company: job.company, title: job.title, url: job.url }, "later");
      setStatuses((s) => ({ ...s, [job.id]: "later" }));
    } else {
      skip([...skipped, job.id]);
    }
    setLastSwipe({ id: job.id, keep });
    if (toDecide.length < 6 && jobs.length < total && !loadingMore) loadMore();
  }

  function undoSwipe() {
    if (!lastSwipe) return;
    if (lastSwipe.keep) {
      removeApplication(lastSwipe.id);
      setStatuses((s) => ({ ...s, [lastSwipe.id]: undefined }));
    } else {
      skip(skipped.filter((id) => id !== lastSwipe.id));
    }
    setLastSwipe(null);
  }

  const currentAppliedIds = () => Object.keys(statuses).filter((id) => hasApplied(statuses[id]));

  const nothingToClear = !q && !query && Object.values(filters).every((v) => !v);

  function clearAll() {
    setLoading(true);
    setQ("");
    setQuery("");
    setFilters({ ...NO_FILTERS });
  }

  const chips: { key: Exclude<keyof Filters, "days" | "visa">; label: string }[] = [
    { key: "intern", label: "Internship" },
    { key: "entry", label: "Entry level" },
    { key: "remote", label: "Remote" },
    { key: "hide_applied", label: "Hide jobs I applied to" },
  ];
  const activeFilters = [
    VISAS.find((v) => v.visa === filters.visa)?.label,
    ...chips.filter((c) => filters[c.key]).map((c) => c.label),
    filters.days !== null && POSTED.find((p) => p.days === filters.days)?.label,
  ].filter(Boolean);

  return (
    <>
      <Header />
      <main className="mx-auto flex max-w-[1240px] flex-col gap-[18px] p-6">
        <section className="rise flex flex-col items-center gap-4 px-2 py-5 text-center">
          <div>
            <p className="text-sm font-bold text-link">Visa-friendly job search</p>
            <h1 className="mt-2 font-display text-[32px] font-semibold leading-[1.1] sm:text-[40px]">Find jobs that will sponsor you</h1>
            <p className="mx-auto mt-2 max-w-[560px] text-[16px] text-muted">New openings at companies that have sponsored student visas before.</p>
          </div>
          {!hasResume && (
            <Link href="/analyze" className="press glow-button rounded-[14px] bg-violet px-6 py-3.5 text-[15px] font-extrabold text-white no-underline">
              Upload your resume to see match scores →
            </Link>
          )}
        </section>

        <section className="rise glow-card flex flex-col gap-3.5 rounded-3xl bg-card p-[18px] shadow-[0_6px_24px_rgba(106,75,239,.07)]" style={{ animationDelay: "80ms" }}>
          <form
            className="flex flex-wrap gap-2.5"
            onSubmit={(e) => {
              e.preventDefault();
              if (q.trim() === query) return;
              setLoading(true);
              setAppliedIds(currentAppliedIds());
              setQuery(q.trim());
            }}
          >
            <label className="flex min-h-[52px] flex-[2_1_280px] items-center gap-2.5 rounded-full bg-lav-2 px-[18px]">
              <span className="sr-only">Role, skill or company</span>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="var(--color-link)" strokeWidth="2.4" strokeLinecap="round" aria-hidden="true">
                <circle cx="11" cy="11" r="7" />
                <path d="M21 21l-4.3-4.3" />
              </svg>
              <input
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Try SDE, RF, data analyst, Stripe…"
                className="min-w-0 flex-1 bg-transparent text-[15px] font-semibold outline-none"
              />
            </label>
            <button className="press glow-button min-h-[52px] rounded-full bg-violet px-7 text-[15px] font-extrabold text-white">Search</button>
          </form>
          <div className="flex flex-wrap items-center gap-2">
            <button
              aria-expanded={filtersOpen}
              aria-controls="job-filters"
              onClick={() => setFiltersOpen((o) => !o)}
              className="press flex min-h-11 items-center gap-2 rounded-full bg-lav px-5 text-sm font-extrabold text-violet-dark"
            >
              Filters
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className={`transition-transform motion-reduce:transition-none ${filtersOpen ? "rotate-180" : ""}`}>
                <path d="M5 9l7 7 7-7" />
              </svg>
            </button>
            {/* Closed: still say what's on, so nobody wonders why a job is missing. */}
            {!filtersOpen && (
              <p className="min-w-0 text-[13px] font-bold text-muted">{activeFilters.length ? activeFilters.join(" · ") : "None selected"}</p>
            )}
            <button
              onClick={clearAll}
              disabled={nothingToClear}
              className="press ml-auto min-h-10 rounded-full px-4 text-[13px] font-extrabold text-link hover:bg-lav disabled:pointer-events-none disabled:opacity-40"
            >
              ✕ Clear all
            </button>
          </div>
          {filtersOpen && (
            <div id="job-filters" className="flex flex-col gap-3.5">
              <div role="group" aria-label="Visa-friendly for" className="flex flex-wrap items-center gap-2">
                <span className="mr-0.5 text-[13px] font-extrabold text-muted">Visa-friendly for</span>
                {VISAS.map((v) => {
                  const on = filters.visa === v.visa;
                  return (
                    <button
                      key={v.visa}
                      aria-pressed={on}
                      onClick={() => {
                        setLoading(true);
                        setAppliedIds(currentAppliedIds());
                        setFilters((f) => ({ ...f, visa: on ? null : v.visa })); // a second click unselects
                      }}
                      className={`press min-h-10 rounded-full border-2 px-4 text-[13px] font-extrabold ${
                        on ? "border-violet bg-lav text-violet-dark" : "border-line bg-card text-soft"
                      }`}
                    >
                      {on ? "✓ " : ""}
                      {v.label}
                    </button>
                  );
                })}
                <p aria-live="polite" className="w-full text-[13px] text-muted empty:hidden">
                  {VISAS.find((v) => v.visa === filters.visa)?.help}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="mr-0.5 text-[13px] font-extrabold text-muted">Show</span>
                {chips.map((c) => {
                  const on = filters[c.key];
                  return (
                    <button
                      key={c.key}
                      aria-pressed={on}
                      onClick={() => {
                        setLoading(true);
                        setAppliedIds(currentAppliedIds());
                        setFilters((f) => ({ ...f, [c.key]: !f[c.key] }));
                      }}
                      className={`press min-h-10 rounded-full border-2 px-4 text-[13px] font-extrabold ${
                        on ? "border-violet bg-lav text-violet-dark" : "border-line bg-card text-soft"
                      }`}
                    >
                      {on ? "✓ " : ""}
                      {c.label}
                    </button>
                  );
                })}
              </div>
              <div role="group" aria-label="When the job was posted" className="flex flex-wrap items-center gap-2">
                <span className="mr-0.5 text-[13px] font-extrabold text-muted">Posted</span>
                {POSTED.map((p) => {
                  const on = filters.days === p.days;
                  return (
                    <button
                      key={p.label}
                      aria-pressed={on}
                      onClick={() => {
                        if (on && p.days === null) return; // "Any time" is already the unselected state
                        setLoading(true);
                        setAppliedIds(currentAppliedIds());
                        setFilters((f) => ({ ...f, days: on ? null : p.days })); // a second click unselects
                      }}
                      className={`press min-h-10 rounded-full border-2 px-4 text-[13px] font-extrabold ${
                        on ? "border-violet bg-lav text-violet-dark" : "border-line bg-card text-soft"
                      }`}
                    >
                      {p.label}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
        </section>

        <div className="flex flex-wrap items-start gap-[18px]">
          <section className="flex min-w-0 flex-[1_1_520px] flex-col gap-3">
            <div className="flex items-center justify-between gap-3">
            <p className="px-1 text-[13px] text-muted">
              {loading ? "Loading jobs…" : error ? "" : (
                <>
                  <strong className="text-[15px] text-ink">{total.toLocaleString()} {total === 1 ? "job" : "jobs"}</strong>
                  {query
                    ? hasResume && !matchPending ? " · closest to your search first, then best match" : " · closest to your search first"
                    : hasResume && !matchPending ? " · best match first" : " · newest first"}
                  {alsoSearched.length > 0 && (
                    <span className="block">
                      Also searching for <strong className="text-ink">{alsoSearched.join(", ")}</strong>
                    </span>
                  )}
                </>
              )}
            </p>
            {!loading && !error && jobs.length > 0 && (
              <button onClick={openSwipe} className="press min-h-11 shrink-0 rounded-full bg-lav px-5 text-[13px] font-extrabold text-violet-dark">
                ♥ Quick swipe
              </button>
            )}
            </div>
            <div role="status" className="empty:-mt-3">
              {loading && slow && (
                <div className="glow-card flex items-start gap-4 rounded-3xl bg-card p-6 text-sm text-muted">
                  <span aria-hidden="true" className="mt-0.5 size-6 shrink-0 animate-spin rounded-full border-[3px] border-lav border-t-violet" />
                  <div>
                    <p className="text-base font-extrabold text-ink">Waking up the job server…</p>
                    <p className="mt-1">It sleeps when nobody is searching. This can take a minute or two, and your jobs will appear here by themselves.</p>
                  </div>
                </div>
              )}
              {!loading && !error && matchPending && (
                <p className="rounded-2xl bg-lav px-5 py-3.5 text-[13px] font-bold text-violet-dark">
                  Your match scores are on the way. They can take a few minutes after the server wakes up, and will appear here by themselves.
                </p>
              )}
            </div>
            {error && !loading && (
              <div className="glow-card flex flex-col items-start gap-3 rounded-3xl bg-card p-6 text-sm text-muted">
                <p><strong className="text-ink">We couldn&apos;t load the jobs.</strong> Please check your internet connection, or try again in a minute.</p>
                <button onClick={tryAgain} className="press min-h-11 rounded-full bg-lav px-5 font-extrabold text-violet-dark">
                  Try again
                </button>
              </div>
            )}
            {!loading && !error && jobs.length === 0 && (
              <div className="glow-card flex flex-col items-start gap-3 rounded-3xl bg-card p-6 text-sm text-muted">
                No jobs match these filters. Try turning one off, or choose a longer time under Posted.
                {!nothingToClear && (
                  <button onClick={clearAll} className="press min-h-11 rounded-full bg-lav px-5 font-extrabold text-violet-dark">
                    Clear all
                  </button>
                )}
              </div>
            )}
            {jobs.map((job, i) => (
              <article
                key={job.id}
                className={`app-card rise relative flex flex-col gap-3 rounded-3xl border-2 bg-card p-[18px] shadow-[0_6px_24px_rgba(106,75,239,.07)] ${
                  selected?.id === job.id ? "border-transparent lg:border-violet" : "border-transparent"
                }`}
                style={{ animationDelay: `${Math.min(i % 30, 8) * 40}ms` }}
              >
                <div className="flex items-start gap-3.5">
                  <CompanyLogo company={job.company} />
                  <div className="min-w-0 flex-1">
                    {/* after: stretches the button over the card, so a tap anywhere opens the details */}
                    <button onClick={() => showDetails(job)} className="text-left after:absolute after:inset-0 after:rounded-3xl text-base font-extrabold hover:text-violet-dark">
                      {job.title}
                    </button>
                    <p className="mt-0.5 text-[13px] text-muted">
                      {job.company} · {job.location || "Location not listed"}
                      {job.remote ? " · Remote" : ""}
                    </p>
                  </div>
                  {job.match && <MatchRing score={job.match.score} />}
                </div>
                <JobChips job={job} visa={filters.visa} />
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-bold text-muted">{timeAgo(job.posted_at)}</span>
                  <div className="relative z-10 flex items-center gap-2">
                    <SaveButton job={job} status={statuses[job.id]} onStatus={(s) => updateStatus(job, s)} />
                    <ApplyButton job={job} status={statuses[job.id]} onStatus={(s) => updateStatus(job, s)} />
                  </div>
                </div>
              </article>
            ))}
            {!loading && !error && jobs.length > 0 && (
              <div className="flex flex-col items-center gap-2 py-3">
                <p className="text-[13px] text-muted">
                  Showing {jobs.length.toLocaleString()} of {total.toLocaleString()}
                </p>
                {moreError && <p className="text-[13px] font-bold text-pink-ink">Could not load more jobs. Please try again.</p>}
                {jobs.length < total && (
                  <button
                    onClick={loadMore}
                    disabled={loadingMore}
                    className="press min-h-[48px] rounded-full bg-lav px-7 text-sm font-extrabold text-violet-dark disabled:opacity-60"
                  >
                    {loadingMore ? "Loading…" : "Load more jobs"}
                  </button>
                )}
              </div>
            )}
          </section>

          {selected && (
            <aside className="rise glow-card sticky top-[84px] hidden min-w-0 flex-[1_1_400px] flex-col gap-[18px] rounded-[28px] bg-card p-6 shadow-[0_10px_34px_rgba(106,75,239,.1)] lg:flex">
              <JobPanel job={selected} status={statuses[selected.id]} onStatus={(s) => updateStatus(selected, s)} />
            </aside>
          )}
        </div>
      </main>
      {sheetOpen && selected && (
        <Sheet label={`${selected.title} at ${selected.company}`} onClose={() => setSheetOpen(false)}>
          <JobPanel job={selected} status={statuses[selected.id]} onStatus={(s) => updateStatus(selected, s)} />
          <Toast text={toast} />
          {party && <Confetti key={party.id} big={party.big} onDone={endParty} />}
        </Sheet>
      )}
      {swiping && (
        <Sheet label="Quick swipe" onClose={() => setSwiping(false)}>
          <SwipeDeck
            jobs={toDecide}
            saved={Object.values(statuses).filter((s) => s === "later").length}
            chips={(job) => <JobChips job={job} visa={filters.visa} />}
            onDecide={decide}
            onUndo={lastSwipe && undoSwipe}
            onDetails={(job) => {
              setSwiping(false);
              showDetails(job);
            }}
            more={jobs.length < total ? { load: loadMore, loading: loadingMore } : null}
          />
        </Sheet>
      )}
      {!sheetOpen && !swiping && (
        <>
          <Toast text={toast} />
          {party && <Confetti key={party.id} big={party.big} onDone={endParty} />}
        </>
      )}
    </>
  );
}

/** The small labels on a job: new, visa history, level, salary… */
function JobChips({ job, visa }: { job: Job; visa: Visa | null }) {
  return (
    <div className="flex flex-wrap gap-1.5 text-xs font-extrabold">
      {isNew(job.posted_at) && <span className="rounded-full bg-violet px-3 py-1 text-white">New</span>}
      {job.h1b && (
        <span className="rounded-full bg-mint-soft px-3 py-1 text-mint-ink">
          H-1B sponsor · {job.h1b.latest_approvals.toLocaleString()} in {fiscalYear(job.h1b)}
        </span>
      )}
      {visa === "green_card" && job.green_card && (
        <span className="rounded-full bg-mint-soft px-3 py-1 text-mint-ink">
          Green cards · {job.green_card.approvals.toLocaleString()} in FY{String(job.green_card.fiscal_year).slice(2)}
        </span>
      )}
      {job.sponsorship_status === "friendly" && !job.visa_accepts?.length && (
        <span className="rounded-full bg-sky-soft px-3 py-1 text-sky-ink">Mentions sponsorship/OPT</span>
      )}
      {job.sponsorship_status === "blocked" && (
        <span className="rounded-full bg-pink-soft px-3 py-1 text-pink-ink">
          {visa === "cpt" || visa === "opt" ? "Won't sponsor H-1B later" : job.sponsorship_reasons[0]}
        </span>
      )}
      {!!job.visa_accepts?.length && (
        <span className="rounded-full bg-mint-soft px-3 py-1 text-mint-ink">
          Accepts {job.visa_accepts.map((v) => VISAS.find((x) => x.visa === v)?.label.replace("F-1 ", "") ?? v).join(", ")}
        </span>
      )}
      {job.level === "internship" && (
        <span className="rounded-full bg-lav px-3 py-1 text-violet-dark">Internship</span>
      )}
      {job.level === "senior" && (
        <span className="rounded-full bg-lav-2 px-3 py-1 text-soft">Senior role</span>
      )}
      {job.search_rank === 2 && (
        <span className="rounded-full bg-lav-2 px-3 py-1 text-soft">Only mentioned in the description</span>
      )}
      {job.salary && <span className="rounded-full bg-sun-soft px-3 py-1 text-sun-ink">{job.salary}</span>}
      {job.match?.missing.length ? (
        <span className="rounded-full bg-lav-2 px-3 py-1 text-soft">Missing: {job.match.missing.join(", ")}</span>
      ) : null}
    </div>
  );
}

function MatchRing({ score }: { score: number }) {
  return (
    <div
      className="flex h-[58px] w-[58px] shrink-0 items-center justify-center rounded-full"
      style={{ background: `conic-gradient(#6A4BEF ${score * 3.6}deg, var(--color-lav) 0deg)` }}
      aria-label={`${score}% match`}
    >
      <div className="flex h-[46px] w-[46px] items-center justify-center rounded-full bg-card font-display text-[15px] font-bold text-violet-dark">
        {score}%
      </div>
    </div>
  );
}

function JobPanel({ job, status, onStatus }: { job: Job; status: ApplicationStatus | undefined; onStatus: (s: ApplicationStatus | undefined) => void }) {
  const bars = useMemo(() => {
    const ys = job.h1b?.by_year ?? [];
    const max = Math.max(1, ...ys.map((y) => y.approvals));
    return ys.slice(-5).map((y) => ({ ...y, h: Math.max(6, Math.round((y.approvals / max) * 70)) }));
  }, [job.h1b]);

  return (
    <>
      <div className="flex items-start gap-3.5">
        <CompanyLogo company={job.company} size={52} />
        <div className="min-w-0 flex-1">
          <p className="text-[13px] text-muted">{job.company} · {job.location}</p>
          <h2 className="mt-1 font-display text-[23px] font-semibold leading-tight">{job.title}</h2>
        </div>
        <SaveButton job={job} status={status} onStatus={onStatus} />
      </div>
      <div className="flex flex-wrap gap-2.5">
        <div className="flex-[1_1_170px]">
          <ApplyButton job={job} status={status} onStatus={onStatus} big />
        </div>
        <Link href={`/analyze?job=${encodeURIComponent(job.id)}`} className="press flex min-h-[52px] flex-[1_1_170px] items-center justify-center rounded-full bg-lav text-[15px] font-extrabold text-violet-dark no-underline">
          Tailor my resume
        </Link>
        {INTERVIEW_READY && <Link
          href={`/interview?job=${encodeURIComponent(job.id)}`}
          className="press flex min-h-[52px] flex-[1_1_170px] items-center justify-center rounded-full bg-lav text-[15px] font-extrabold text-violet-dark no-underline"
        >
          Practice interview
        </Link>}
      </div>
      <p className="-mt-1.5 truncate rounded-2xl bg-lav-2 px-3.5 py-2.5 text-[13px] text-soft">
        Applies on <strong>{safeHost(job.url)}</strong> · via {job.source}
      </p>

      <div className="flex flex-col gap-3.5 rounded-[22px] bg-lav-2 p-[18px]">
        <p className="font-display text-[17px] font-semibold">Visa insights</p>
        {job.h1b ? (
          <>
            <div className="grid grid-cols-2 gap-2.5">
              <Stat label={`H-1B approvals (${fiscalYear(job.h1b)})`} value={job.h1b.latest_approvals.toLocaleString()} />
              <Stat label="Approval rate" value={job.h1b.approval_rate != null ? `${Math.round(job.h1b.approval_rate * 100)}%` : "n/a"} />
            </div>
            {bars.length > 1 && (
              <div>
                <p className="mb-2 text-xs font-bold text-muted">H-1B approvals by year</p>
                <div className="flex h-[92px] items-end gap-3">
                  {bars.map((b) => (
                    <div key={b.fy} className="flex flex-1 flex-col items-center gap-1">
                      <span className="text-[11px] font-bold text-soft">{b.approvals.toLocaleString()}</span>
                      <div className="w-full rounded-t-[10px] rounded-b-[4px]" style={{
                          height: b.h,
                          background: b.fy === job.h1b?.latest_fiscal_year ? "#6A4BEF" : b.partial ? "transparent" : "var(--color-bar)",
                          border: b.partial ? "2px dashed var(--color-bar)" : undefined,
                        }} />
                      <span className="text-[11px] font-bold text-muted">FY{String(b.fy).slice(2)}{b.partial && "*"}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
            {bars.some((b) => b.partial) && (
              <p className="text-xs text-muted">
                * {bars.filter((b) => b.partial).map((b) => b.fy).join(", ")} data covers only part of the year, so the number looks low.
              </p>
            )}
            <p className="text-xs text-muted">From USCIS H-1B Employer Data Hub.</p>
          </>
        ) : (
          <p className="text-sm text-soft">No H-1B filings found for this employer name. Check the company on the USCIS data hub before applying.</p>
        )}
        {job.green_card && (
          <>
            <Stat label={`Green card applications approved (FY${String(job.green_card.fiscal_year).slice(2)})`} value={job.green_card.approvals.toLocaleString()} />
            <p className="text-xs text-muted">First step of a green card (PERM), October to September. From the US Department of Labor.</p>
          </>
        )}
      </div>

      <div className="flex flex-col gap-2">
        <p className="font-display text-[17px] font-semibold">Job description check</p>
        {job.sponsorship_status === "blocked" ? (
          job.sponsorship_reasons.map((r) => <p key={r} className="text-[13px] font-bold text-pink-ink">✕ {r}</p>)
        ) : job.sponsorship_status === "friendly" ? (
          job.sponsorship_reasons.map((r) => <p key={r} className="text-[13px] font-bold text-mint-ink">✓ {r}</p>)
        ) : (
          <p className="text-[13px] font-bold text-mint-ink">✓ No &quot;US citizens only&quot; or &quot;no sponsorship&quot; wording found</p>
        )}
      </div>

      {job.match && (
        <div className="flex flex-col gap-1.5 rounded-[22px] bg-pink-soft px-[18px] py-4">
          <div className="flex items-baseline justify-between">
            <p className="font-display text-[17px] font-semibold">Your match</p>
            <span className="font-display text-[22px] font-bold text-pink-ink">{job.match.score}%</span>
          </div>
          <p className="text-[13px] text-soft">
            {job.match.label}.{job.match.missing.length ? ` Missing required: ${job.match.missing.join(", ")}.` : ""}
          </p>
          {job.match.senior_penalty > 0 && (
            <p className="text-[13px] text-soft">
              Lowered by {job.match.senior_penalty} points: this is a senior role and your resume shows less than 5 years of experience.
            </p>
          )}
        </div>
      )}

      {job.skills?.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {job.skills.map((s) => (
            <span key={s} className="rounded-full bg-lav-2 px-2.5 py-1 text-xs font-bold text-soft">{s}</span>
          ))}
        </div>
      )}
    </>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="lift rounded-2xl bg-card px-3.5 py-3">
      <div className="text-xs font-bold text-muted">{label}</div>
      <div className="mt-0.5 font-display text-[22px] font-semibold">{value}</div>
    </div>
  );
}

function safeHost(url: string) {
  try {
    return new URL(url).host;
  } catch {
    return url;
  }
}
