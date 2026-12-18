export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export type H1B = {
  employer_key: string;
  display_name: string;
  latest_fiscal_year: number; // last full year, or a partial one if there is nothing else
  latest_partial?: boolean;
  latest_approvals: number;
  total_approvals: number;
  approval_rate: number | null;
  by_year: { fy: number; approvals: number; denials: number; partial?: boolean }[];
};

export type Visa = "cpt" | "opt" | "stem_opt" | "h1b" | "green_card";

export type Job = {
  id: string;
  source: string;
  company: string;
  title: string;
  location: string;
  url: string;
  description?: string;
  posted_at: string | null;
  remote: boolean;
  salary: string;
  level: string;
  skills: string[];
  sponsorship_status: "friendly" | "unclear" | "blocked";
  sponsorship_reasons: string[];
  visa_accepts?: Visa[]; // what the job post says yes to (in search results)
  h1b: H1B | null;
  green_card?: { approvals: number; fiscal_year: number } | null; // approved PERM applications, the first step
  search_rank?: 0 | 1 | 2; // 0 the title says it, 1 related, 2 only the description says it
  match?: { score: number; label: string; missing: string[]; senior_penalty: number };
};

export type SkillResult = { skill: string; required: boolean; status: "found" | "partial" | "missing"; note: string };
export type Check = { id: string; status: "pass" | "warn" | "fail"; message: string; fix: string };

export type Analysis = {
  match: {
    score: number;
    label: string;
    summary: string;
    breakdown: { keywords: number; similarity: number; requirements: number };
    skills: SkillResult[];
  };
  ats: { score: number; passed: number; warnings: number; issues: number; checks: Check[] };
  sponsorship: { status: "friendly" | "unclear" | "blocked"; reasons: string[]; evidence: string[] };
  resume_text: string;
};

const TRIES = 4;
const TRY_MS = 75_000; // waking up and loading all jobs takes a minute or two
const PAUSE_MS = 3_000;

/** fetch for reading jobs. The free server sleeps when nobody uses it and can drop requests while it
 *  wakes up, so this tries again instead of failing or waiting forever. Stops when `signal` aborts. */
async function patientFetch(url: string, init: RequestInit = {}, signal?: AbortSignal): Promise<Response> {
  for (let attempt = 1; ; attempt++) {
    const control = new AbortController();
    const stop = () => control.abort();
    const timer = setTimeout(stop, TRY_MS);
    signal?.addEventListener("abort", stop);
    try {
      const r = await fetch(url, { ...init, signal: control.signal });
      if (![502, 503, 504].includes(r.status) || attempt === TRIES) return r;
    } catch {
      if (signal?.aborted || attempt === TRIES) throw new Error("We couldn't reach the job server");
    } finally {
      clearTimeout(timer);
      signal?.removeEventListener("abort", stop);
    }
    await new Promise((done) => setTimeout(done, PAUSE_MS));
    if (signal?.aborted) throw new Error("Stopped");
  }
}

async function handle<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let msg = `Request failed (${r.status})`;
    try {
      const body = await r.json();
      if (body?.detail) msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {}
    throw new Error(msg);
  }
  return r.json() as Promise<T>;
}

/** match_pending: the server just started and can't compare with the resume yet; ask again in a while.
 *  also_searched: full names behind short forms, e.g. "SDE" -> ["software engineer"] */
type JobPage = { jobs: Job[]; total: number; also_searched?: string[]; match_pending?: boolean };

export async function searchJobs(body: {
  q?: string;
  sponsor_only?: boolean;
  hide_blocked?: boolean;
  visa?: Visa | null; // used instead of the two above
  level?: string[]; // any of these; empty = all
  remote?: boolean | null;
  resume_text?: string | null;
  offset?: number;
  exclude_ids?: string[];
  posted_within_days?: number | null;
}, signal?: AbortSignal): Promise<JobPage> {
  const r = await patientFetch(`${API_URL}/jobs/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }, signal);
  return handle<JobPage>(r);
}

export async function getJob(id: string): Promise<Job> {
  return handle<Job>(await patientFetch(`${API_URL}/jobs/${encodeURIComponent(id)}`));
}

export async function analyze(file: File, jobDescription: string): Promise<Analysis> {
  const fd = new FormData();
  fd.append("resume", file);
  fd.append("job_description", jobDescription);
  return handle<Analysis>(await fetch(`${API_URL}/analyze`, { method: "POST", body: fd }));
}
