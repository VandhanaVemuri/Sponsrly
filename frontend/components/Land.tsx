"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { LogoMark, Wordmark } from "./Logo";

/** The frame around the home and login pages. .land turns on the showy effects in globals.css; the other pages stay calm. */
export function LandShell({ children, nav }: { children: React.ReactNode; nav?: React.ReactNode }) {
  return (
    <div className="land min-h-screen overflow-x-clip bg-[var(--l-bg)] text-[var(--l-text)]">
      <div className="scroll-line" aria-hidden="true" />
      <header className="sticky top-0 z-30 border-b border-[var(--l-line)] bg-[var(--l-bg)]/80 backdrop-blur-xl">
        <div className="mx-auto flex max-w-[1180px] items-center gap-6 px-5 py-3.5 sm:px-8">
          <Link href="/" className="flex items-center gap-2.5 text-[var(--l-text)] no-underline">
            <LogoMark size={38} />
            <Wordmark className="text-[24px]" />
          </Link>
          {nav}
        </div>
      </header>
      {children}
      <footer className="border-t border-[var(--l-line)]">
        <div className="mx-auto flex max-w-[1180px] flex-wrap items-center gap-x-6 gap-y-2 px-5 py-8 text-[13px] text-[var(--l-muted)] sm:px-8">
          <span className="font-bold">© 2026 Sponsrly</span>
          <span>Visa data: USCIS H-1B Employer Data Hub and U.S. Department of Labor PERM records.</span>
          <span>Not legal advice. Check with your school&apos;s DSO.</span>
        </div>
      </footer>
    </div>
  );
}

/** Shows its children with a small rise when they scroll into view. */
export function Reveal({ children, className = "", delay = 0, as: Tag = "div" }: { children: React.ReactNode; className?: string; delay?: number; as?: "div" | "li" }) {
  const ref = useRef<HTMLElement | null>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(
      ([e]) => {
        if (e.isIntersecting) {
          setSeen(true);
          io.disconnect();
        }
      },
      { rootMargin: "0px 0px -8% 0px" },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return (
    <Tag
      ref={(el: HTMLElement | null) => {
        ref.current = el;
      }}
      className={`reveal ${seen ? "is-in" : ""} ${className}`}
      style={{ transitionDelay: `${delay}ms` }}
    >
      {children}
    </Tag>
  );
}

/**
 * Makes the card inside dance and glow (see .dance in globals.css). This outer box stays still and
 * catches the mouse or finger, so a moving card never slips away from it and flickers.
 */
export function Dance({ children, className = "h-full", style }: { children: React.ReactNode; className?: string; style?: React.CSSProperties }) {
  const glow = (e: React.PointerEvent<HTMLElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    e.currentTarget.style.setProperty("--gx", `${e.clientX - r.left}px`);
    e.currentTarget.style.setProperty("--gy", `${e.clientY - r.top}px`);
  };
  return (
    <div className={`dance ${className}`} style={style} onPointerMove={glow} onPointerDown={glow}>
      {children}
    </div>
  );
}

/** Leans its children towards the mouse in 3D. Touch is left alone, so scrolling stays calm. */
export function Tilt({ children }: { children: React.ReactNode }) {
  return (
    <div
      onPointerMove={(e) => {
        if (e.pointerType !== "mouse") return;
        const r = e.currentTarget.getBoundingClientRect();
        e.currentTarget.style.setProperty("--ry", `${((e.clientX - r.left) / r.width - 0.5) * 9}deg`);
        e.currentTarget.style.setProperty("--rx", `${((e.clientY - r.top) / r.height - 0.5) * -7}deg`);
      }}
      onPointerLeave={(e) => {
        e.currentTarget.style.removeProperty("--rx");
        e.currentTarget.style.removeProperty("--ry");
      }}
    >
      <div className="tilt">{children}</div>
    </div>
  );
}

/**
 * The background behind the headline: slow colored lights and a grid. It glows where the mouse or finger is,
 * and a tap sends out a ring. It listens on the section around it, so it works over text too and never blocks a click.
 * With wholePage it stays put behind everything while the page scrolls, and is calmer: no rings.
 */
export function Backdrop({ wholePage = false }: { wholePage?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  const rings = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    const area = wholePage ? document.documentElement : el?.parentElement;
    if (!el || !area) return;
    let fade: ReturnType<typeof setTimeout> | undefined;
    const light = (e: PointerEvent) => {
      const r = el.getBoundingClientRect();
      el.style.setProperty("--gx", `${e.clientX - r.left}px`);
      el.style.setProperty("--gy", `${e.clientY - r.top}px`);
      el.classList.add("is-lit");
      clearTimeout(fade);
    };
    const tap = (e: PointerEvent) => {
      light(e);
      if (wholePage) return; // calm pages: no rings while working
      const r = el.getBoundingClientRect();
      const ring = document.createElement("i");
      ring.style.left = `${e.clientX - r.left}px`;
      ring.style.top = `${e.clientY - r.top}px`;
      rings.current?.append(ring);
      setTimeout(() => ring.remove(), 1100);
    };
    // A finger has no "hover", so its glow stays a moment after it lifts.
    const leave = (e: PointerEvent) => {
      clearTimeout(fade);
      fade = setTimeout(() => el.classList.remove("is-lit"), e.pointerType === "mouse" ? 0 : 900);
    };
    area.addEventListener("pointermove", light);
    area.addEventListener("pointerdown", tap);
    area.addEventListener("pointerleave", leave);
    area.addEventListener("pointercancel", leave);
    return () => {
      clearTimeout(fade);
      el.classList.remove("is-lit");
      area.removeEventListener("pointermove", light);
      area.removeEventListener("pointerdown", tap);
      area.removeEventListener("pointerleave", leave);
      area.removeEventListener("pointercancel", leave);
    };
  }, [wholePage]);
  return (
    <div ref={ref} className={`pointer-events-none inset-0 overflow-hidden ${wholePage ? "backdrop-page fixed -z-10" : "absolute"}`} aria-hidden="true">
      <div className="aurora absolute inset-0">
        <i />
        <i />
        <i />
      </div>
      <div className="land-grid absolute inset-0" />
      <div className="touch-glow absolute inset-0" />
      <div className="touch-grid absolute inset-0" />
      <div ref={rings} className="touch-rings absolute inset-0" />
    </div>
  );
}

/** Counts up to a number once. Screen readers get the final number only. */
export function CountUp({ to, className }: { to: number; className?: string }) {
  const [n, setN] = useState(0);
  useEffect(() => {
    const ms = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 1400;
    const begin = performance.now();
    let frame = requestAnimationFrame(function step(t) {
      const p = ms ? Math.min(1, Math.max(0, (t - begin) / ms)) : 1;
      setN(Math.round(to * (1 - (1 - p) ** 3)));
      if (p < 1) frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [to]);
  return (
    <span className={className}>
      <span aria-hidden="true">{n.toLocaleString("en-US")}</span>
      <span className="sr-only">{to.toLocaleString("en-US")}</span>
    </span>
  );
}
