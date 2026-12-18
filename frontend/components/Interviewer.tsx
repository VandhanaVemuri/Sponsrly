"use client";

import { useEffect, useState } from "react";

export type Mood = "idle" | "speaking" | "listening" | "thinking";

/** The drawing of Ava. Without a label it's decoration, hidden from screen readers. */
export function AvaFace({ mood = "idle", open = 0, className, label }: { mood?: Mood; open?: number; className?: string; label?: string }) {
  const mouthH = 1.5 + open * 9;
  return (
    <svg viewBox="0 0 240 200" className={className} role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true}>
      {/* shoulders and blazer */}
      <path d="M40 200c4-38 34-58 80-58s76 20 80 58z" fill="#3b2f7a" />
      <path d="M100 146l20 30 20-30z" fill="#f4efff" />
      {/* neck */}
      <path d="M106 120h28v30c-8 6-20 6-28 0z" fill="#d9a07f" />
      {/* hair, back */}
      <path d="M66 92c-4-46 24-70 54-70s58 24 54 70c-2 30-8 46-14 54H80c-6-8-12-24-14-54z" fill="#2c1d1a" />
      {/* face */}
      <ellipse cx="120" cy="88" rx="40" ry="46" fill="#e8b392" />
      {/* hair, front */}
      <path d="M78 80c4-30 24-44 46-42 20 2 38 16 40 42-14-6-30-18-38-30-10 16-30 26-48 30z" fill="#2c1d1a" />
      {/* brows */}
      <path d="M95 74q9-5 18 0M127 74q9-5 18 0" stroke="#2c1d1a" strokeWidth="3" strokeLinecap="round" fill="none" />
      {/* eyes */}
      <g className="ava-blink">
        <ellipse cx="104" cy="86" rx="4.5" ry="5" fill="#241e3a" />
        <ellipse cx="136" cy="86" rx="4.5" ry="5" fill="#241e3a" />
        <circle cx="105.5" cy="84.5" r="1.4" fill="#fff" />
        <circle cx="137.5" cy="84.5" r="1.4" fill="#fff" />
      </g>
      {/* cheeks and nose */}
      <ellipse cx="96" cy="102" rx="7" ry="4" fill="#e0457e" opacity=".18" />
      <ellipse cx="144" cy="102" rx="7" ry="4" fill="#e0457e" opacity=".18" />
      <path d="M120 92q-3 9 0 11" stroke="#c98a6a" strokeWidth="2.2" strokeLinecap="round" fill="none" />
      {/* mouth */}
      {mood === "speaking" ? (
        <ellipse cx="120" cy={113 + mouthH / 3} rx={8 + open * 2} ry={mouthH / 2 + 1} fill="#8a2a45" />
      ) : (
        <path d="M110 112q10 8 20 0" stroke="#8a2a45" strokeWidth="3" strokeLinecap="round" fill="none" />
      )}
      {/* earrings */}
      <circle cx="80" cy="100" r="3" fill="#ffd36e" />
      <circle cx="160" cy="100" r="3" fill="#ffd36e" />
    </svg>
  );
}

/** Ava, the drawn interviewer. Her mouth moves while she speaks; she nods a little while listening. */
export function Interviewer({ mood }: { mood: Mood }) {
  const [open, setOpen] = useState(0); // how far the mouth is open, 0 to 1

  useEffect(() => {
    if (mood !== "speaking") return;
    const t = setInterval(() => setOpen(Math.random() < 0.2 ? 0.1 : 0.35 + Math.random() * 0.65), 110);
    return () => {
      clearInterval(t);
      setOpen(0);
    };
  }, [mood]);

  return (
    <div className="relative grid aspect-[4/3] w-full place-items-center overflow-hidden rounded-[28px] bg-gradient-to-b from-lav to-lav-2">
      <AvaFace mood={mood} open={open} className={`h-[88%] ${mood === "listening" ? "ava-nod" : ""}`} label={`Ava, the interviewer, ${mood === "idle" ? "waiting" : mood}`} />

      <span className="absolute left-3 top-3 rounded-full bg-card/90 px-3 py-1 text-xs font-extrabold text-ink">Ava · Interviewer</span>
      {mood === "listening" && (
        <span className="absolute bottom-3 left-3 flex items-center gap-1.5 rounded-full bg-mint-soft px-3 py-1 text-xs font-extrabold text-mint-ink">
          <span className="ava-dot h-2 w-2 rounded-full bg-mint" /> Listening
        </span>
      )}
      {mood === "thinking" && (
        <span className="absolute bottom-3 left-3 flex items-center gap-1 rounded-full bg-card/90 px-3 py-1.5 text-xs font-extrabold text-muted" aria-label="Thinking">
          <span className="ava-dot h-1.5 w-1.5 rounded-full bg-violet" />
          <span className="ava-dot h-1.5 w-1.5 rounded-full bg-violet [animation-delay:.2s]" />
          <span className="ava-dot h-1.5 w-1.5 rounded-full bg-violet [animation-delay:.4s]" />
        </span>
      )}
    </div>
  );
}
