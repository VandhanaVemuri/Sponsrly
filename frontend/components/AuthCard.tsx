"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useLayoutEffect, useState } from "react";

import { authMessage, MIN_PASSWORD } from "@/lib/auth";
import { supabase } from "@/lib/supabase";

import { Field, INPUT, PasswordField } from "./Fields";

const SPARKS = Array.from({ length: 12 }, (_, i) => ({
  deg: i * 30,
  color: ["#6A4BEF", "#FF8FB1", "#FFC857", "#3CC9A0", "#7CC4FF", "#E0457E"][i % 6],
}));
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

type Step =
  | "login" // email + password
  | "signup" // email + new password
  | "forgot" // ask for the email, then send a code
  | "code" // type the emailed code
  | "password" // choose a new password after a "forgot" code
  | "done";

/** Log in, create an account, or reset a password. Without Supabase keys it runs in local mode: anything works. */
export function AuthCard({ startWith = "login" }: { startWith?: "login" | "signup" }) {
  const router = useRouter();
  const [step, setStep] = useState<Step>(startWith);
  const [codeFor, setCodeFor] = useState<"signup" | "forgot">("signup");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    supabase?.auth.getUser().then(({ data }) => {
      if (data.user) router.replace("/jobs");
    });
  }, [router]);

  // Next.js keeps this page's state when you navigate away (cacheComponents). Clear it, so
  // coming back never shows an old step or a typed password.
  useLayoutEffect(() => {
    return () => {
      setStep(startWith);
      setEmail("");
      setPassword("");
      setCode("");
      setError(null);
      setNotice(null);
      setBusy(false);
    };
  }, [startWith]);

  const address = email.trim();
  const validEmail = EMAIL_RE.test(address);

  function go(next: Step) {
    setStep(next);
    setPassword("");
    setCode("");
    setError(null);
    setNotice(null);
  }

  /** Runs one form action with the button disabled. The action returns an error message, or nothing. */
  async function run(action: () => Promise<string | void>) {
    if (busy) return;
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const problem = await action();
      if (problem) setError(problem);
    } catch {
      setError("Something went wrong. Check your connection and try again.");
    } finally {
      setBusy(false);
    }
  }

  function askForCode(reason: "signup" | "forgot") {
    go("code");
    setCodeFor(reason);
  }

  const login = () =>
    run(async () => {
      if (!validEmail) return "Please enter a valid email address";
      if (!password) return "Enter your password";
      if (supabase) {
        const { error } = await supabase.auth.signInWithPassword({ email: address, password });
        if (error?.code === "email_not_confirmed") {
          const { error: sendError } = await supabase.auth.resend({ type: "signup", email: address });
          if (sendError) return authMessage(sendError);
          return askForCode("signup");
        }
        if (error) return authMessage(error);
      }
      router.push("/jobs");
    });

  const signup = () =>
    run(async () => {
      if (!validEmail) return "Please enter a valid email address";
      if (password.length < MIN_PASSWORD) return `Use at least ${MIN_PASSWORD} characters for your password`;
      if (supabase) {
        const { data, error } = await supabase.auth.signUp({ email: address, password });
        if (error) return authMessage(error);
        if (data.session) return setStep("done"); // email confirmation is turned off in Supabase
        // For an email that already has an account, Supabase sends nothing and returns no identities.
        if (data.user && !data.user.identities?.length) {
          return "You already have an account. Log in instead, or use “Forgot or never set a password?” there.";
        }
      }
      askForCode("signup");
    });

  const sendForgotCode = () =>
    run(async () => {
      if (!validEmail) return "Please enter a valid email address";
      if (supabase) {
        const { error } = await supabase.auth.signInWithOtp({ email: address, options: { shouldCreateUser: false } });
        if (error) return authMessage(error);
      }
      askForCode("forgot");
    });

  const resend = () =>
    run(async () => {
      if (supabase) {
        const { error } =
          codeFor === "signup"
            ? await supabase.auth.resend({ type: "signup", email: address })
            : await supabase.auth.signInWithOtp({ email: address, options: { shouldCreateUser: false } });
        if (error) return authMessage(error);
      }
      setCode("");
      setNotice("We sent a new code. Use the newest email.");
    });

  const verify = () =>
    run(async () => {
      if (code.length !== 6) return "Enter the 6-digit code from your email";
      if (supabase) {
        const { error } = await supabase.auth.verifyOtp({ email: address, token: code, type: "email" });
        if (error) return "That code didn't work. Check it, or send a new one.";
      }
      go(codeFor === "signup" ? "done" : "password");
    });

  const savePassword = () =>
    run(async () => {
      if (password.length < MIN_PASSWORD) return `Use at least ${MIN_PASSWORD} characters for your password`;
      if (supabase) {
        const { error } = await supabase.auth.updateUser({ password });
        if (error) return authMessage(error);
      }
      go("done");
    });

  const emailField = (
    <Field label="Email address">
      <input
        type="email"
        name="email"
        autoComplete="username"
        value={email}
        onChange={(e) => { setEmail(e.target.value); setError(null); }}
        placeholder="you@university.edu"
        className={INPUT}
      />
    </Field>
  );
  const passwordField = (isNew: boolean) => (
    <PasswordField isNew={isNew} value={password} onChange={(v) => { setPassword(v); setError(null); }} />
  );
  const messages = (
    <div aria-live="polite" className="contents">
      {error && <p className="-mt-1.5 text-[13px] font-extrabold text-danger">{error}</p>}
      {notice && <p className="-mt-1.5 text-[13px] font-extrabold text-mint-ink">{notice}</p>}
    </div>
  );

  return (
    <div className="rise glow-card flex w-full max-w-[420px] flex-col gap-[18px] rounded-[32px] bg-card px-8 py-9 shadow-[0_20px_60px_rgba(106,75,239,.12)]">
      {step === "login" && (
        <Form onSubmit={login}>
          <Heading title="Welcome back!" text="Log in with your email and password." />
          {emailField}
          {passwordField(false)}
          {messages}
          <Submit busy={busy} label="Log in" busyLabel="Logging in…" />
          <TextButton onClick={() => go("forgot")}>Forgot or never set a password?</TextButton>
          <Divider />
          <button type="button" onClick={() => go("signup")} className="press min-h-[52px] rounded-full border-2 border-line bg-card text-[15px] font-extrabold">
            Create an account
          </button>
        </Form>
      )}

      {step === "signup" && (
        <Form onSubmit={signup}>
          <Heading title="Create your account" text="We'll email you a code once, to check it's you. After that you log in with your password." />
          {emailField}
          {passwordField(true)}
          {messages}
          <Submit busy={busy} label="Create account" busyLabel="Creating…" />
          <p className="text-center text-sm text-muted">
            Already have an account? <TextButton onClick={() => go("login")}>Log in</TextButton>
          </p>
        </Form>
      )}

      {step === "forgot" && (
        <Form onSubmit={sendForgotCode}>
          <Heading title="Set a new password" text="Enter your email. We'll send a 6-digit code, then you can choose a new password." />
          {emailField}
          {messages}
          <Submit busy={busy} label="Send me a code" busyLabel="Sending…" />
          <TextButton onClick={() => go("login")}>Back to log in</TextButton>
        </Form>
      )}

      {step === "code" && (
        <Form onSubmit={verify}>
          <div>
            <h2 className="mb-1.5 font-display text-[28px] font-semibold">Check your inbox</h2>
            <p className="text-[15px] text-muted">
              We sent a 6-digit code to <strong className="text-ink">{address}</strong>
              {supabase ? ". If you don't see it, check your spam folder." : " (local mode: type any 6 digits)"}
            </p>
          </div>
          <Field label="6-digit code">
            <input
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              value={code}
              onChange={(e) => { setCode(e.target.value.replace(/\D/g, "").slice(0, 6)); setError(null); }}
              placeholder="••••••"
              className="min-h-[60px] rounded-[18px] bg-lav-2 text-center font-display text-[26px] font-bold tracking-[14px] outline-none focus:ring-[3px] focus:ring-ring"
            />
          </Field>
          {messages}
          <Submit busy={busy} label="Verify" busyLabel="Checking…" />
          <div className="flex justify-between">
            <TextButton onClick={() => go(codeFor)}>Change email</TextButton>
            <TextButton onClick={resend}>Resend code</TextButton>
          </div>
        </Form>
      )}

      {step === "password" && (
        <Form onSubmit={savePassword}>
          <Heading title="Choose a password" text="You're logged in. Set a password so you don't need a code next time." />
          {/* Lets the browser save the password under the right email. */}
          <input type="email" name="email" autoComplete="username" value={address} readOnly hidden />
          {passwordField(true)}
          {messages}
          <Submit busy={busy} label="Save password" busyLabel="Saving…" />
          <TextButton onClick={() => go("done")}>Skip for now</TextButton>
        </Form>
      )}

      {step === "done" && <Done />}
    </div>
  );
}

function Form({ onSubmit, children }: { onSubmit: () => void; children: React.ReactNode }) {
  return (
    <form
      noValidate
      className="flex flex-col gap-[18px]"
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit();
      }}
    >
      {children}
    </form>
  );
}

function Heading({ title, text }: { title: string; text: string }) {
  return (
    <div>
      <h2 className="mb-1.5 font-display text-[28px] font-semibold">{title}</h2>
      <p className="text-[15px] text-muted">{text}</p>
    </div>
  );
}

function Submit({ busy, label, busyLabel }: { busy: boolean; label: string; busyLabel: string }) {
  return (
    <button type="submit" disabled={busy} className="press min-h-[54px] rounded-full bg-violet text-base font-extrabold text-white disabled:opacity-60">
      {busy ? busyLabel : label}
    </button>
  );
}

function TextButton({ onClick, children }: { onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" onClick={onClick} className="min-h-[40px] text-[13px] font-extrabold text-link">
      {children}
    </button>
  );
}

function Divider() {
  return (
    <div className="flex items-center gap-3 text-[13px] font-bold text-muted">
      <span className="h-px flex-1 bg-line" />
      New here?
      <span className="h-px flex-1 bg-line" />
    </div>
  );
}

function Done() {
  return (
    <div className="flex flex-col items-center gap-4 py-3 text-center">
      <div className="relative h-[88px] w-[88px]">
        <span className="ripple" style={{ background: "rgba(106,75,239,.25)" }} />
        {SPARKS.map((s) => (
          <span key={s.deg} className="spark" style={{ transform: `rotate(${s.deg}deg)` }}>
            <i style={{ background: s.color, width: 10, height: 10 }} />
          </span>
        ))}
        <div className="pop flex h-[88px] w-[88px] items-center justify-center rounded-full bg-mint text-[40px] font-extrabold text-white">✓</div>
      </div>
      <h2 className="font-display text-[28px] font-semibold">You&apos;re in!</h2>
      <p className="text-[15px] text-muted">Next, upload your resume so we can match you to jobs.</p>
      <Link href="/analyze" className="press flex min-h-[54px] w-full items-center justify-center rounded-full bg-violet text-base font-extrabold text-white no-underline">
        Upload my resume
      </Link>
      <Link href="/jobs" className="text-sm font-extrabold text-link">Skip, show me jobs</Link>
    </div>
  );
}
