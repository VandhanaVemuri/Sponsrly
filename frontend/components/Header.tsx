"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { supabase } from "@/lib/supabase";

import { Backdrop } from "./Land";
import { LogoMark, Wordmark } from "./Logo";
import { MenuPage } from "./MenuPage";

export function Header() {
  const [loggedIn, setLoggedIn] = useState<boolean | null>(supabase ? null : false); // null = still checking

  useEffect(() => {
    if (!supabase) return;
    supabase.auth.getUser().then(({ data }) => setLoggedIn(!!data.user));
    const { data: sub } = supabase.auth.onAuthStateChange((_e, session) => setLoggedIn(!!session));
    return () => sub.subscription.unsubscribe();
  }, []);

  return (
    <>
      <Backdrop wholePage />
      <div className="scroll-line" aria-hidden="true" />
      <header className="bright sticky top-0 z-20 border-b border-line bg-card">
        <div className="mx-auto flex max-w-[1240px] items-center justify-between gap-3 px-6 py-3">
          <Link href="/jobs" className="flex items-center gap-2.5 text-ink no-underline">
            <LogoMark />
            <Wordmark />
            <span className="hidden rounded-full bg-pink-soft px-2.5 py-1 text-xs font-extrabold text-pink-ink sm:block">for F-1 students</span>
          </Link>
          <div className="flex items-center gap-3">
            <MenuPage loggedIn={loggedIn} />
            {loggedIn !== null && (
              <Link
                href={loggedIn ? "/profile" : "/login"}
                className="press hidden min-h-11 items-center rounded-[14px] bg-violet px-5 text-sm font-extrabold text-white no-underline sm:flex"
              >
                {loggedIn ? "Profile" : "Log in"}
              </Link>
            )}
          </div>
        </div>
      </header>
    </>
  );
}
