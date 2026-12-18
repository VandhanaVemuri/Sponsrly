"use client";

import { API_URL } from "./api";
import { supabase } from "./supabase";

export type Turn = { role: "interviewer" | "student"; text: string };
export type InterviewJob = { job_id?: string | null; title: string; company: string };
export type Feedback = {
  score: number;
  headline: string;
  strengths: string[];
  improve: string[];
  answers: { question: string; went_well: string; to_improve: string; stronger_answer: string }[];
};
export type Interview = {
  id: string;
  created_at: string;
  role: string;
  company: string;
  minutes: number;
  score: number;
  feedback: Feedback;
  transcript: Turn[];
};
export type SavedIn = "account" | "browser";

// ---------- the backend ----------

async function post<T>(path: string, body: unknown): Promise<T> {
  const token = supabase ? (await supabase.auth.getSession()).data.session?.access_token : undefined;
  let r: Response;
  try {
    r = await fetch(`${API_URL}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error("Couldn't reach Sponsrly. Check your internet and try again.");
  }
  if (!r.ok) {
    let msg = "Something went wrong. Try again in a moment.";
    try {
      const detail = (await r.json())?.detail;
      if (typeof detail === "string") msg = detail;
    } catch {}
    throw new Error(msg);
  }
  return r.json() as Promise<T>;
}

export function nextLine(body: { job: InterviewJob; turns: Turn[]; minutes: number; elapsed_seconds: number; name: string }) {
  return post<{ say: string; end: boolean }>("/interview/reply", body);
}

export function getFeedback(job: InterviewJob, turns: Turn[]) {
  return post<Feedback>("/interview/feedback", { job, turns });
}

// ---------- saved interviews ----------
// In the student's account (table "interviews"), or in this browser if that isn't possible.

type Local = Interview & { synced: boolean };
const keyFor = (userId: string | null) => `sponsrly.interviews.${userId ?? "guest"}`;

function readLocal(userId: string | null): Local[] {
  try {
    return JSON.parse(localStorage.getItem(keyFor(userId)) || "[]");
  } catch {
    return [];
  }
}

function writeLocal(userId: string | null, list: Local[]) {
  try {
    localStorage.setItem(keyFor(userId), JSON.stringify(list.slice(0, 30)));
  } catch {}
}

async function currentUserId(): Promise<string | null> {
  if (!supabase) return null;
  return (await supabase.auth.getSession()).data.session?.user.id ?? null;
}

async function upload(userId: string, it: Interview): Promise<boolean> {
  if (!supabase) return false;
  const { error } = await supabase.from("interviews").upsert({ ...it, user_id: userId }).select("id");
  if (error) console.warn("Interview saved in this browser only:", error.message);
  return !error;
}

const newestFirst = (a: Interview, b: Interview) => Date.parse(b.created_at) - Date.parse(a.created_at);

export async function listInterviews(): Promise<{ list: Interview[]; savedIn: SavedIn }> {
  const userId = await currentUserId();
  let local = readLocal(userId);
  if (!supabase || !userId) return { list: local, savedIn: "browser" };

  // Try again to upload the ones that couldn't be uploaded before.
  for (const it of local.filter((l) => !l.synced)) {
    const plain: Interview & { synced?: boolean } = { ...it };
    delete plain.synced;
    if (await upload(userId, plain)) it.synced = true;
  }
  writeLocal(userId, local);

  const { data, error } = await supabase
    .from("interviews")
    .select("id, created_at, role, company, minutes, score, feedback, transcript")
    .order("created_at", { ascending: false })
    .limit(30);
  if (error) return { list: local, savedIn: "browser" };
  local = local.filter((l) => !l.synced);
  return { list: [...local, ...(data as Interview[])].sort(newestFirst), savedIn: local.length ? "browser" : "account" };
}

export async function saveInterview(it: Interview): Promise<SavedIn> {
  const userId = await currentUserId();
  const synced = !!userId && (await upload(userId, it));
  // Uploaded ones are kept here too, so the list shows right away next time.
  writeLocal(userId, [{ ...it, synced }, ...readLocal(userId).filter((l) => l.id !== it.id)]);
  return synced ? "account" : "browser";
}

/** At logout: forget the copies that are safely in an account. */
export function clearSyncedInterviews() {
  try {
    for (const key of Object.keys(localStorage)) {
      if (!key.startsWith("sponsrly.interviews.")) continue;
      const left = (JSON.parse(localStorage.getItem(key) || "[]") as Local[]).filter((l) => !l.synced);
      if (left.length) localStorage.setItem(key, JSON.stringify(left));
      else localStorage.removeItem(key);
    }
  } catch {}
}
