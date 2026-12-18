"use client";

import { useEffect } from "react";

const COLORS = ["#6A4BEF", "#FF8FB1", "#FFC857", "#3CC9A0", "#7CC4FF"];
// Fixed numbers that look random, so every drawing of the page is the same.
const PIECES = Array.from({ length: 70 }, (_, i) => ({
  left: (i * 37) % 100,
  delay: ((i * 53) % 60) / 100,
  drift: ((i * 71) % 160) - 80,
  turn: 360 + ((i * 97) % 540),
  color: COLORS[i % COLORS.length],
}));

/** Paper falling over the whole screen, once. Remove it on `onDone`, or it plays again when the page comes back. */
export function Confetti({ big, onDone }: { big: boolean; onDone: () => void }) {
  useEffect(() => {
    const t = setTimeout(onDone, 3000);
    return () => clearTimeout(t);
  }, [onDone]);

  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-40 overflow-hidden">
      {PIECES.slice(0, big ? 70 : 24).map((p, i) => (
        <i
          key={i}
          className="confetti"
          style={{ left: `${p.left}%`, background: p.color, animationDelay: `${p.delay}s`, "--drift": `${p.drift}px`, "--turn": `${p.turn}deg` } as React.CSSProperties}
        />
      ))}
    </div>
  );
}
