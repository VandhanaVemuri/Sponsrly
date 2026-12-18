"use client";

import { supabase } from "./supabase";

/** The student's latest resume text, used to score every job in the feed. */
export function getResumeText(): string | null {
  try {
    return localStorage.getItem("sponsrly.resume_text");
  } catch {
    return null;
  }
}

export function setResumeText(text: string) {
  try {
    localStorage.setItem("sponsrly.resume_text", text);
  } catch {}
}

export function clearResumeText() {
  try {
    localStorage.removeItem("sponsrly.resume_text");
  } catch {}
}

/**
 * "later" = kept with the heart, to look at again. "saved" = opened the company page but not applied yet.
 * Anything else counts as applied.
 */
export type ApplicationStatus = "later" | "saved" | "applied" | "interview" | "offer" | "rejected";
export type Application = {
  job_id: string;
  company: string;
  title: string;
  url: string;
  applied_at: string; // "later": when it was kept. "saved": when the page was opened
  status: ApplicationStatus;
};

export const hasApplied = (status: ApplicationStatus | undefined) => !!status && status !== "saved" && status !== "later";

const LOCAL_KEY = "sponsrly.applications";
const SKIPPED_KEY = "sponsrly.skipped";

/** Jobs swiped left in this browser. They stay in the list, but aren't offered for swiping again. */
export function getSkipped(): string[] {
  try {
    return JSON.parse(localStorage.getItem(SKIPPED_KEY) || "[]");
  } catch {
    return [];
  }
}

export function setSkipped(ids: string[]) {
  try {
    localStorage.setItem(SKIPPED_KEY, JSON.stringify(ids.slice(-1000)));
  } catch {}
}

/** user_id keeps each person's list separate when several people log in on one browser. */
/** synced: this copy is also in the student's account. Anything else still has to be uploaded. */
type LocalApplication = Application & { user_id?: string | null; synced?: boolean };

function readLocal(): LocalApplication[] {
  try {
    return JSON.parse(localStorage.getItem(LOCAL_KEY) || "[]");
  } catch {
    return [];
  }
}

async function currentUserId(): Promise<string | null> {
  if (!supabase) return null;
  const { data } = await supabase.auth.getUser();
  return data.user?.id ?? null;
}

function writeLocal(list: LocalApplication[]) {
  try {
    localStorage.setItem(LOCAL_KEY, JSON.stringify(list));
  } catch {}
}

// Reads and changes run one after another, so quick clicks can't be saved (or overwritten) in the wrong order.
let queue: Promise<unknown> = Promise.resolve();
function inOrder<T>(task: () => Promise<T>): Promise<T> {
  const result = queue.then(task);
  queue = result.catch(() => {});
  return result;
}

const belongsTo = (userId: string | null) => (a: LocalApplication) => (a.user_id ?? null) === userId;

/** Returns true once the application is in the student's account. */
async function upload(userId: string, app: Application): Promise<boolean> {
  if (!supabase) return false;
  const { error } = await supabase.from("applications").upsert(
    { user_id: userId, job_id: app.job_id, status: app.status, applied_at: app.applied_at },
    { onConflict: "user_id,job_id" },
  );
  if (error) console.warn("Application saved in this browser only:", error.message);
  return !error;
}

/** Save a job's status in this browser and, when logged in, to Supabase too. */
export function setApplicationStatus(app: Omit<Application, "applied_at" | "status">, status: ApplicationStatus) {
  return inOrder(async () => {
    const userId = await currentUserId();
    const entry: LocalApplication = {
      job_id: app.job_id, company: app.company, title: app.title, url: app.url,
      applied_at: new Date().toISOString(), status, user_id: userId,
    };
    const others = readLocal().filter((a) => a.job_id !== app.job_id || !belongsTo(userId)(a));
    writeLocal([entry, ...others]);
    if (userId && (await upload(userId, entry))) writeLocal([{ ...entry, synced: true }, ...others]);
  }).catch((e) => console.warn("Could not save application:", e));
}

export function removeApplication(jobId: string) {
  return inOrder(async () => {
    const userId = await currentUserId();
    writeLocal(readLocal().filter((a) => a.job_id !== jobId || !belongsTo(userId)(a)));
    if (supabase && userId) {
      const { error } = await supabase.from("applications").delete().eq("user_id", userId).eq("job_id", jobId);
      if (error) console.warn("Could not remove application:", error.message);
    }
  }).catch((e) => console.warn("Could not remove application:", e));
}

/** Logged in: the account's applications, after uploading any saved only in this browser. Otherwise: this browser's list. */
export function listApplications(): Promise<Application[]> {
  return inOrder(async () => {
    const userId = await currentUserId();
    const all = readLocal();
    const local = all.filter(belongsTo(userId));
    if (!supabase || !userId) return local;

    const { data, error } = await supabase
      .from("applications")
      .select("job_id,status,applied_at,jobs(company,title,url)")
      .order("applied_at", { ascending: false });
    if (error || !data) return local; // offline: show the copy from last time

    const remote = data.map((row): LocalApplication => {
      const job = (Array.isArray(row.jobs) ? row.jobs[0] : row.jobs) as
        | { company: string; title: string; url: string }
        | null;
      return {
        job_id: row.job_id as string,
        status: row.status as ApplicationStatus,
        applied_at: row.applied_at as string,
        company: job?.company ?? "",
        title: job?.title ?? "",
        url: job?.url ?? "",
        user_id: userId,
        synced: true,
      };
    });

    // Upload what isn't in the account yet, unless the account has a newer change from another device.
    const time = (a: Application) => new Date(a.applied_at).getTime();
    const merged = new Map(remote.map((a) => [a.job_id, a]));
    for (const a of local) {
      const other = merged.get(a.job_id);
      if (a.synced || (other && time(other) >= time(a))) continue;
      merged.set(a.job_id, { ...a, synced: await upload(userId, a) });
    }
    const list = [...merged.values()].sort((a, b) => time(b) - time(a));
    writeLocal([...list, ...all.filter((a) => !belongsTo(userId)(a))]);
    return list;
  });
}
