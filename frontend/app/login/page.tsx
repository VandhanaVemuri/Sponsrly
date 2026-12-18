"use client";

import Link from "next/link";
import { useSyncExternalStore } from "react";

import { AuthCard } from "@/components/AuthCard";
import { Backdrop, LandShell } from "@/components/Land";

const never = () => () => {};
const wantsNewAccount = () => new URLSearchParams(window.location.search).has("new");

export default function LoginPage() {
  // /login?new=1 (from "Get started") opens on "Create an account".
  const isNew = useSyncExternalStore(never, wantsNewAccount, () => false);
  return (
    <LandShell
      nav={
        <Link href="/" className="ml-auto flex min-h-11 items-center px-2 text-sm font-extrabold text-[var(--l-muted)] no-underline hover:text-[var(--l-text)]">
          ← Back to home
        </Link>
      }
    >
      <main className="relative flex min-h-[calc(100vh-150px)] items-center justify-center px-5 py-14">
        <Backdrop />
        <div className="land-glow pointer-events-none absolute left-1/2 top-1/2 h-[520px] w-[520px] -translate-x-1/2 -translate-y-1/2" aria-hidden="true" />
        <div className="relative flex w-full flex-col items-center gap-6">
          <p className="rise text-center font-display text-[28px] font-semibold leading-tight sm:text-[34px]">
            Jobs that will sponsor you,
            <br />
            <span className="land-hl bg-clip-text text-transparent">all in one place</span>
          </p>
          <div className="auth-flip flex w-full justify-center [&>div]:border [&>div]:border-[var(--l-line)] [&>div]:shadow-[0_30px_90px_rgba(0,0,0,.35)]">
            <AuthCard key={isNew ? "new" : "login"} startWith={isNew ? "signup" : "login"} />
          </div>
        </div>
      </main>
    </LandShell>
  );
}
