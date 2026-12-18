export function LogoMark({ size = 40 }: { size?: number }) {
  return (
    <div
      className="float flex items-center justify-center rounded-[14px] bg-violet"
      style={{ width: size, height: size }}
    >
      <svg width={size * 0.65} height={size * 0.65} viewBox="0 0 24 24" fill="none" strokeWidth="2.7"
        strokeLinecap="round" strokeLinejoin="round" role="img" aria-label="Sponsrly logo">
        <path d="M3.5 6.5l4.2 11 4.2-11" stroke="#FFFFFF" />
        <path d="M12.1 6.5l4.2 11 4.2-11" stroke="#FFC8DA" />
        <path d="M20.6 2.2v2.6M19.3 3.5h2.6" stroke="#FFE08A" strokeWidth="1.6" />
      </svg>
    </div>
  );
}

export function Wordmark({ className = "text-2xl" }: { className?: string }) {
  return (
    <span className={`font-display font-bold tracking-tight ${className}`}>
      Sponsrly<span className="text-pink">.</span>
    </span>
  );
}
