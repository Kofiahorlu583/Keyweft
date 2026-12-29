import { useState } from 'react'
import { SEVERITIES, type Severity } from '../lib/api'
import { stamp } from '../lib/format'
import { SEV_LABEL, sevVar } from './ui'

/** Health score across completed scans. Single series: no legend, title names it. */
export function HealthLine({ points }: { points: { at: number; health: number; findings: number }[] }) {
  const [hover, setHover] = useState<number | null>(null)
  const W = 560, H = 140, padL = 28, padR = 12, padT = 12, padB = 22
  if (points.length === 0) return null
  const x = (i: number) => points.length === 1 ? padL + (W - padL - padR) / 2 : padL + (i * (W - padL - padR)) / (points.length - 1)
  const y = (v: number) => padT + ((100 - v) * (H - padT - padB)) / 100
  const d = points.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p.health).toFixed(1)}`).join(' ')
  const hp = hover != null ? points[hover] : null
  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-[140px]" role="img"
        aria-label={`Health score over ${points.length} scans, latest ${points[points.length - 1].health}`}
        onMouseLeave={() => setHover(null)}
        onMouseMove={(e) => {
          const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect()
          const px = ((e.clientX - r.left) / r.width) * W
          let best = 0
          points.forEach((_, i) => { if (Math.abs(x(i) - px) < Math.abs(x(best) - px)) best = i })
          setHover(best)
        }}>
        {[0, 50, 100].map((v) => (
          <g key={v}>
            <line x1={padL} x2={W - padR} y1={y(v)} y2={y(v)} stroke="var(--border)" strokeWidth="1" />
            <text x={padL - 6} y={y(v) + 3} textAnchor="end" fontSize="10" fill="var(--text-3)">{v}</text>
          </g>
        ))}
        {hover != null && <line x1={x(hover)} x2={x(hover)} y1={padT} y2={H - padB} stroke="var(--border-strong)" strokeWidth="1" />}
        <path d={d} fill="none" stroke="var(--accent)" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
        {points.map((p, i) => (
          <circle key={i} cx={x(i)} cy={y(p.health)} r={hover === i || points.length === 1 ? 4 : 2.5}
            fill="var(--accent)" stroke="var(--surface)" strokeWidth="2" />
        ))}
        <text x={padL} y={H - 6} fontSize="10" fill="var(--text-3)">{stamp(points[0].at)}</text>
        {points.length > 1 && <text x={W - padR} y={H - 6} fontSize="10" fill="var(--text-3)" textAnchor="end">{stamp(points[points.length - 1].at)}</text>}
      </svg>
      {hp && hover != null && (
        <div className="pointer-events-none absolute top-1 rounded-md bg-surface-3 px-2.5 py-1.5 text-[12px]"
          style={{ left: `${(x(hover) / W) * 100}%`, transform: `translateX(${hover > points.length / 2 ? '-105%' : '5%'})`, boxShadow: 'var(--shadow)' }}>
          <div className="text-fg-3">{stamp(hp.at)}</div>
          <div><span className="font-medium tabular-nums">{hp.health}</span> <span className="text-fg-2">health</span></div>
          <div><span className="font-medium tabular-nums">{hp.findings}</span> <span className="text-fg-2">findings</span></div>
        </div>
      )}
    </div>
  )
}

/** Open findings by severity: labelled horizontal bars (status colour + text label, never colour alone). */
export function SeverityBars({ counts, onPick }: { counts: Record<Severity, number>; onPick?: (s: Severity) => void }) {
  const max = Math.max(1, ...SEVERITIES.map((s) => counts[s] ?? 0))
  return (
    <ul className="space-y-1">
      {SEVERITIES.map((s) => {
        const n = counts[s] ?? 0
        return (
          <li key={s}>
            <button onClick={() => onPick?.(s)} disabled={!n} title={`${n} ${SEV_LABEL[s]} findings`}
              className="group grid w-full grid-cols-[72px_1fr_28px] items-center gap-3 rounded px-1 py-1 text-left hover:bg-surface-2 disabled:hover:bg-transparent disabled:cursor-default">
              <span className="text-fg-2 text-[12px]">{SEV_LABEL[s]}</span>
              <span className="h-2 rounded-r bg-surface-2 overflow-hidden">
                <span className="block h-full rounded-r" style={{ width: `${(n / max) * 100}%`, background: sevVar(s), minWidth: n ? 4 : 0 }} />
              </span>
              <span className="text-right tabular-nums text-[12px] text-fg">{n}</span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}
