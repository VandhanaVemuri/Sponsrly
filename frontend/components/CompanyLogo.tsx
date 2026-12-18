import Image from "next/image";

import { logoFor } from "@/lib/logos";

const COLORS = [
  "bg-lav text-violet-dark", "bg-pink-soft text-pink-ink", "bg-mint-soft text-mint-ink",
  "bg-sun-soft text-sun-ink", "bg-sky-soft text-sky-ink",
];

/** The company's logo, or its first letter when we don't have one. Decoration: the name is always next to it. */
export function CompanyLogo({ company, size = 48 }: { company: string; size?: number }) {
  const src = logoFor(company);
  const box = { width: size, height: size };
  if (!src) {
    const color = COLORS[(company.charCodeAt(0) || 0) % COLORS.length];
    return (
      <span aria-hidden="true" style={box} className={`grid shrink-0 place-items-center rounded-2xl font-display text-xl font-bold ${color}`}>
        {company[0]}
      </span>
    );
  }
  return (
    <span aria-hidden="true" style={box} className="grid shrink-0 place-items-center overflow-hidden rounded-2xl border border-line bg-white">
      <Image src={src} alt="" width={size} height={size} unoptimized draggable={false} className="h-[68%] w-[68%] rounded-[6px] object-contain" />
    </span>
  );
}
