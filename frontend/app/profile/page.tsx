"use client";

import type { User } from "@supabase/supabase-js";
import Link from "next/link";
import { useEffect, useLayoutEffect, useState } from "react";

import { Field, INPUT, PasswordField } from "@/components/Fields";
import { Header } from "@/components/Header";
import { authMessage, logout, MIN_PASSWORD } from "@/lib/auth";
import { supabase } from "@/lib/supabase";

type Message = { ok: boolean; text: string } | null;

export default function ProfilePage() {
  const [user, setUser] = useState<User | null | undefined>(supabase ? undefined : null); // undefined = still checking
  const [leaving, setLeaving] = useState(false);

  useEffect(() => {
    supabase?.auth.getUser().then(({ data }) => setUser(data.user));
  }, []);

  return (
    <>
      <Header />
      <main className="mx-auto flex max-w-[720px] flex-col gap-4 p-6">
        <h1 className="rise text-center font-display text-[30px] font-semibold leading-tight sm:text-[36px]">Profile</h1>
        {user === undefined && <p className="text-muted">Loading…</p>}
        {user === null && (
          <Card title="Account">
            <p className="text-sm text-soft">Log in to see your name, email and password settings.</p>
            <Link href="/login" className="press self-start rounded-full bg-violet px-7 py-3.5 text-sm font-extrabold text-white no-underline">
              Log in
            </Link>
          </Card>
        )}
        {user && (
          <>
            <Account user={user} />
            <Password email={user.email ?? ""} />
          </>
        )}
        {user && (
          <Card title="Log out">
            <p className="text-sm text-soft">This also removes your uploaded resume from this browser.</p>
            <button
              onClick={() => {
                setLeaving(true);
                logout();
              }}
              disabled={leaving}
              className="press min-h-12 self-start rounded-full bg-pink-soft px-7 text-sm font-extrabold text-pink-ink disabled:opacity-60"
            >
              {leaving ? "Logging out…" : "Log out"}
            </button>
          </Card>
        )}
      </main>
    </>
  );
}

function Account({ user }: { user: User }) {
  const [saved, setSaved] = useState<string | null>(null); // null until loaded
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<Message>(null);

  useEffect(() => {
    supabase?.from("profiles").select("full_name").eq("id", user.id).maybeSingle().then(({ data, error }) => {
      if (error) return setMessage({ ok: false, text: "Could not load your name. Refresh the page to try again." });
      setSaved(data?.full_name ?? "");
      setName(data?.full_name ?? "");
    });
  }, [user.id]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    if (!supabase || busy) return;
    setBusy(true);
    setMessage(null);
    const full_name = name.trim();
    const { error } = await supabase.from("profiles").upsert({ id: user.id, email: user.email, full_name });
    setBusy(false);
    if (error) return setMessage({ ok: false, text: "Could not save your name. Please try again." });
    setSaved(full_name);
    setName(full_name);
    setMessage({ ok: true, text: "Name saved." });
  }

  return (
    <Card title="Account">
      <div className="flex items-center gap-4">
        <div aria-hidden="true" className="flex h-16 w-16 shrink-0 items-center justify-center rounded-full bg-lav font-display text-2xl font-bold text-violet-dark">
          {(saved || user.email || "?")[0].toUpperCase()}
        </div>
        <div className="min-w-0">
          <p className="truncate font-extrabold">{saved || "Add your name"}</p>
          <p className="truncate text-sm text-muted">{user.email}</p>
        </div>
      </div>
      <form onSubmit={save} className="flex flex-col gap-3.5">
        <Field label="Name">
          <input
            name="name"
            autoComplete="name"
            maxLength={100}
            value={name}
            disabled={saved === null}
            onChange={(e) => {
              setName(e.target.value);
              setMessage(null);
            }}
            placeholder="Your full name"
            className={INPUT}
          />
        </Field>
        <Field label="Email">
          <input type="email" value={user.email ?? ""} readOnly className={`${INPUT} text-muted`} />
        </Field>
        <Note message={message} />
        <SaveButton disabled={busy || saved === null || name.trim() === saved}>{busy ? "Saving…" : "Save name"}</SaveButton>
      </form>
    </Card>
  );
}

/** Changing the password needs the current one, or a code sent by email when the student doesn't know it. */
function Password({ email }: { email: string }) {
  const [open, setOpen] = useState(false);
  const [byCode, setByCode] = useState(false);
  const [current, setCurrent] = useState("");
  const [code, setCode] = useState("");
  const [next, setNext] = useState("");
  const [verified, setVerified] = useState(false); // a code works only once, so don't check it again after a weak password
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<Message>(null);

  function reset() {
    setOpen(false);
    setByCode(false);
    setCurrent("");
    setCode("");
    setNext("");
    setVerified(false);
    setBusy(false);
    setMessage(null);
  }
  // Next.js keeps this page's state after leaving it. Never keep a typed password.
  useLayoutEffect(() => reset, []);

  async function run(action: () => Promise<Message>) {
    if (busy) return;
    setBusy(true);
    setMessage(null);
    try {
      setMessage(await action());
    } catch {
      setMessage({ ok: false, text: "Something went wrong. Check your connection and try again." });
    } finally {
      setBusy(false);
    }
  }

  const sendCode = () =>
    run(async () => {
      if (!supabase) return null;
      const { error } = await supabase.auth.signInWithOtp({ email, options: { shouldCreateUser: false } });
      if (error) return { ok: false, text: authMessage(error) };
      setByCode(true);
      setVerified(false);
      setCode("");
      return { ok: true, text: `We sent a 6-digit code to ${email}.` };
    });

  const save = () =>
    run(async () => {
      if (!supabase) return null;
      if (!verified && (byCode ? code.length !== 6 : !current)) {
        return { ok: false, text: byCode ? "Enter the 6-digit code from your email." : "Enter your current password." };
      }
      if (next.length < MIN_PASSWORD) return { ok: false, text: `Use at least ${MIN_PASSWORD} characters for your new password.` };
      if (!verified) {
        const { error } = byCode
          ? await supabase.auth.verifyOtp({ email, token: code, type: "email" })
          : await supabase.auth.signInWithPassword({ email, password: current });
        if (error) {
          if (byCode) return { ok: false, text: "That code didn't work. Check it, or send a new one." };
          return { ok: false, text: error.code === "invalid_credentials" ? "Your current password isn't right." : authMessage(error) };
        }
        setVerified(true);
      }
      const { error } = await supabase.auth.updateUser({ password: next });
      if (error) return { ok: false, text: error.code === "same_password" ? "That's already your password. Choose a different one." : authMessage(error) };
      reset();
      return { ok: true, text: "Password changed. Use the new one next time you log in." };
    });

  return (
    <Card title="Password">
      {!open ? (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="text-lg font-bold tracking-[4px] text-soft" role="img" aria-label="Password is hidden">••••••••</span>
            <button
              onClick={() => {
                setOpen(true);
                setMessage(null);
              }}
              className="press min-h-11 rounded-full bg-lav px-5 text-sm font-extrabold text-violet-dark"
            >
              Change password
            </button>
          </div>
          <Note message={message} />
        </>
      ) : (
        <form
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            save();
          }}
          className="flex flex-col gap-3.5"
        >
          {/* Lets the browser save the password under the right email. */}
          <input type="email" name="email" autoComplete="username" value={email} readOnly hidden />
          {byCode ? (
            <Field label="6-digit code from your email">
              <input
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                value={code}
                disabled={verified}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
                className={INPUT}
              />
            </Field>
          ) : (
            <PasswordField label="Current password" isNew={false} value={current} onChange={setCurrent} />
          )}
          <PasswordField label={`New password (at least ${MIN_PASSWORD} characters)`} isNew value={next} onChange={setNext} />
          <Note message={message} />
          <div className="flex flex-wrap items-center gap-3">
            <SaveButton disabled={busy}>{busy ? "Please wait…" : "Save new password"}</SaveButton>
            <button type="button" onClick={reset} className="min-h-11 px-2 text-sm font-extrabold text-muted">
              Cancel
            </button>
          </div>
          <button type="button" onClick={sendCode} disabled={busy} className="min-h-10 self-start text-left text-[13px] font-extrabold text-link disabled:opacity-60">
            {byCode ? "Send a new code" : "Forgot it, or never set one? Email me a code"}
          </button>
        </form>
      )}
    </Card>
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

function SaveButton({ disabled, children }: { disabled: boolean; children: React.ReactNode }) {
  return (
    <button type="submit" disabled={disabled} className="press min-h-12 self-start rounded-full bg-violet px-7 text-sm font-extrabold text-white disabled:opacity-50">
      {children}
    </button>
  );
}

function Note({ message }: { message: Message }) {
  return (
    <p aria-live="polite" className={`text-[13px] font-extrabold empty:hidden ${message?.ok ? "text-mint-ink" : "text-danger"}`}>
      {message?.text}
    </p>
  );
}
