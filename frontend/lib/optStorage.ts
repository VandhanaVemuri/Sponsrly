"use client";

import type { Opt } from "./opt";
import { supabase } from "./supabase";

/** savedIn: "account" = on every device, "browser" = only here (logged out, or the account couldn't be reached). */
export type SavedIn = "account" | "browser";
type Saved = { opt: Opt | null; updated_at: string }; // opt null = the student cleared it
type Local = Saved & { synced: boolean };

// One entry per student, because several people can log in on one browser.
const PREFIX = "sponsrly.opt.";
const keyFor = (userId: string | null) => PREFIX + (userId ?? "guest");

function readLocal(userId: string | null): Local | null {
  try {
    return JSON.parse(localStorage.getItem(keyFor(userId)) || "null");
  } catch {
    return null;
  }
}

function writeLocal(userId: string | null, saved: Local) {
  try {
    localStorage.setItem(keyFor(userId), JSON.stringify(saved));
  } catch {}
}

async function currentUserId(): Promise<string | null> {
  if (!supabase) return null;
  // getSession also works offline, so the student still sees this browser's copy.
  const { data } = await supabase.auth.getSession();
  return data.session?.user.id ?? null;
}

async function upload(userId: string, saved: Saved): Promise<boolean> {
  if (!supabase) return false;
  // select() returns the changed rows: without it, changing no row at all looks like success.
  const { data, error } = await supabase.from("profiles").update({ opt_tracker: saved }).eq("id", userId).select("id");
  if (error) console.warn("OPT tracker saved in this browser only:", error.message);
  return !error && data.length === 1;
}

/** The newest copy: from the account, or from this browser if that one hasn't been uploaded yet. */
export async function loadOpt(): Promise<{ opt: Opt | null; savedIn: SavedIn }> {
  const userId = await currentUserId();
  const local = readLocal(userId);
  if (!supabase || !userId) return { opt: local?.opt ?? null, savedIn: "browser" };

  const { data, error } = await supabase.from("profiles").select("opt_tracker").eq("id", userId).maybeSingle();
  if (error) return { opt: local?.opt ?? null, savedIn: "browser" };
  const remote = (data?.opt_tracker ?? null) as Saved | null;

  if (local && !local.synced && (!remote || Date.parse(local.updated_at) > Date.parse(remote.updated_at))) {
    const synced = await upload(userId, { opt: local.opt, updated_at: local.updated_at });
    writeLocal(userId, { ...local, synced });
    return { opt: local.opt, savedIn: synced ? "account" : "browser" };
  }
  if (remote) writeLocal(userId, { ...remote, synced: true });
  return { opt: remote?.opt ?? null, savedIn: "account" };
}

// One save at a time, so quick changes can't arrive in the wrong order.
let queue: Promise<unknown> = Promise.resolve();

export function saveOpt(opt: Opt | null): Promise<SavedIn> {
  const saved: Saved = { opt, updated_at: new Date().toISOString() };
  const result = queue.then(async (): Promise<SavedIn> => {
    const userId = await currentUserId();
    writeLocal(userId, { ...saved, synced: false });
    if (!userId || !(await upload(userId, saved))) return "browser";
    writeLocal(userId, { ...saved, synced: true });
    return "account";
  });
  queue = result.catch(() => {});
  return result;
}

/** At logout: remove copies that are safely in an account. Keep the others, or they would be lost. */
export function clearSyncedOpt() {
  try {
    for (const key of Object.keys(localStorage)) {
      if (key.startsWith(PREFIX) && JSON.parse(localStorage.getItem(key) || "null")?.synced) localStorage.removeItem(key);
    }
  } catch {}
}
