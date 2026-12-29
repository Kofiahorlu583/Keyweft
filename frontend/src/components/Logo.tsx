// The weft mark: three file threads (horizontal) crossed by three variable
// threads (vertical), woven over/under. The third variable thread is broken
// where it should cross the middle file: that break is configuration drift.

export function Mark({ size = 20, className = '' }: { size?: number; className?: string }) {
  const knock = 'var(--mark-bg, var(--bg-sidebar))'
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" strokeLinecap="round" aria-hidden className={className}>
      <path d="M3 5h18M3 12h18M3 19h18" stroke="currentColor" strokeWidth="2.2" />
      <path d="M5 3.6v2.8M12 10.6v2.8M5 17.6v2.8" stroke={knock} strokeWidth="4.6" />
      <path d="M5 3v18M12 3v18" stroke="currentColor" strokeWidth="2.2" />
      <path d="M10.6 5h2.8M3.6 12h2.8M10.6 19h2.8" stroke={knock} strokeWidth="4.6" />
      <path d="M10.2 5h3.6M3.2 12h3.6M10.2 19h3.6" stroke="currentColor" strokeWidth="2.2" />
      <path d="M19 3v5.2M19 15.8V21" stroke="var(--accent)" strokeWidth="2.2" />
      <circle cx="19" cy="12" r="1.3" fill="var(--accent)" />
    </svg>
  )
}

export function Wordmark({ size = 20 }: { size?: number }) {
  return (
    <span className="inline-flex items-center gap-2 text-fg">
      <Mark size={size} />
      <span className="font-semibold tracking-[-0.01em]" style={{ fontSize: size * 0.72 }}>Keyweft</span>
    </span>
  )
}

/** Loading indicator built from the mark: threads light up in weave order. */
export function Weave({ size = 28, label = 'Loading' }: { size?: number; label?: string }) {
  const rows = [5, 12, 19]
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" className="weave" role="img" aria-label={label}>
      {rows.map((y, i) => (
        <line key={`h${y}`} x1="3" x2="21" y1={y} y2={y} className="anim" style={{ animationDelay: `${i * 0.18}s` }} />
      ))}
      {rows.map((x, i) => (
        <line key={`v${x}`} y1="3" y2="21" x1={x} x2={x} className="on anim" style={{ animationDelay: `${0.54 + i * 0.18}s` }} />
      ))}
    </svg>
  )
}
