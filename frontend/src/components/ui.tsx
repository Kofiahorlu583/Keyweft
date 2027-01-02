import { CheckCircle2, CircleAlert, Info, X } from 'lucide-react'
import { useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import type { Severity } from '../lib/api'
import { cx } from '../lib/format'
import { useApp } from '../lib/state'
import { Weave } from './Logo'

// ------------------------------------------------------------------ Button
type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'
const VARIANTS: Record<Variant, string> = {
  primary: 'bg-accent text-accent-ink hover:brightness-110 border-transparent font-medium',
  secondary: 'bg-surface-2 text-fg border-line-strong hover:bg-surface-3',
  ghost: 'bg-transparent text-fg-2 border-transparent hover:bg-surface-2 hover:text-fg',
  danger: 'bg-transparent text-critical border-line-strong hover:bg-[var(--diff-del)]',
}
export function Button({ variant = 'secondary', size = 'md', className, icon, children, ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: 'sm' | 'md'; icon?: ReactNode }) {
  return (
    <button
      {...rest}
      className={cx('inline-flex items-center justify-center gap-1.5 rounded-md border whitespace-nowrap transition-[background-color,filter,color] duration-150 disabled:opacity-50',
        size === 'sm' ? 'h-7 px-2.5 text-[12px]' : 'h-8 px-3 text-[13px]', VARIANTS[variant], className)}
    >
      {icon}
      {children}
    </button>
  )
}

// ------------------------------------------------------------------ Severity
export const SEV_LABEL: Record<Severity, string> = { critical: 'Critical', high: 'High', medium: 'Medium', low: 'Low', info: 'Info' }
export const sevVar = (s: Severity | null | undefined) => (s ? `var(--${s})` : 'transparent')

export function SevDot({ s, className }: { s: Severity; className?: string }) {
  return <span aria-hidden className={cx('inline-block size-1.5 rounded-full shrink-0', className)} style={{ background: sevVar(s) }} />
}

export function SevBadge({ s }: { s: Severity }) {
  return (
    <span className="inline-flex items-center gap-1.5 h-5 px-1.5 rounded border border-line text-[11px] font-medium" style={{ color: sevVar(s) }}>
      <SevDot s={s} />
      {SEV_LABEL[s]}
    </span>
  )
}

export function Badge({ children, tone = 'neutral', className, title }: { children: ReactNode; tone?: 'neutral' | 'accent' | 'warn' | 'danger'; className?: string; title?: string }) {
  const t = { neutral: 'text-fg-2 border-line', accent: 'text-accent border-[color-mix(in_srgb,var(--accent)_35%,transparent)] bg-accent-soft', warn: 'text-medium border-line', danger: 'text-critical border-line' }[tone]
  return <span title={title} className={cx('inline-flex items-center gap-1 h-5 px-1.5 rounded border text-[11px] font-medium whitespace-nowrap', t, className)}>{children}</span>
}

export function StatusBadge({ status, resolution }: { status: string; resolution?: string | null }) {
  if (status === 'open') return <Badge tone={resolution === 'regressed' ? 'danger' : 'neutral'}>{resolution === 'regressed' ? 'Regressed' : 'Open'}</Badge>
  if (status === 'resolved') return <Badge tone="accent">{resolution === 'no_longer_detected' ? 'Fixed' : 'Resolved'}</Badge>
  return <Badge>Ignored</Badge>
}

// ------------------------------------------------------------------ Panel / Empty / Loader
export function Panel({ title, actions, children, className, bodyClass }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string; bodyClass?: string }) {
  return (
    <section className={cx('panel min-w-0', className)}>
      {(title || actions) && (
        <header className="panel-head">
          <h2 className="text-[13px] font-medium text-fg">{title}</h2>
          {actions && <div className="flex items-center gap-1">{actions}</div>}
        </header>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  )
}

export function Empty({ title, body, action, compact }: { title: string; body?: ReactNode; action?: ReactNode; compact?: boolean }) {
  return (
    <div className={cx('flex flex-col items-center text-center', compact ? 'py-8 px-4' : 'py-16 px-6')}>
      <svg width="56" height="40" viewBox="0 0 56 40" className="mb-4" aria-hidden>
        {[8, 20, 32].map((y) => <line key={y} x1="4" x2="52" y1={y} y2={y} stroke="var(--border-strong)" strokeWidth="1.5" strokeLinecap="round" />)}
        {[12, 28].map((x) => <line key={x} y1="2" y2="38" x1={x} x2={x} stroke="var(--border-strong)" strokeWidth="1.5" strokeLinecap="round" />)}
        <line y1="2" y2="38" x1="44" x2="44" stroke="var(--accent)" strokeWidth="1.5" strokeLinecap="round" strokeDasharray="4 4" />
      </svg>
      <p className="text-[14px] font-medium text-fg">{title}</p>
      {body && <div className="mt-1 max-w-sm text-fg-2">{body}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function Loading({ label = 'Loading' }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-3 py-16 text-fg-3" role="status">
      <Weave size={22} label={label} />
      <span>{label}…</span>
    </div>
  )
}

export function ErrorNote({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex items-start gap-3 rounded-md border border-line bg-[var(--diff-del)] px-3 py-2.5 text-fg" role="alert">
      <CircleAlert size={15} className="mt-0.5 text-critical shrink-0" />
      <div className="flex-1">{message}</div>
      {onRetry && <Button size="sm" variant="ghost" onClick={onRetry}>Retry</Button>}
    </div>
  )
}

// ------------------------------------------------------------------ Dialog
export function Dialog({ open, onClose, title, children, footer, width = 520 }: { open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode; width?: number }) {
  const ref = useRef<HTMLDivElement>(null)
  // Kept in a ref: callers pass a new onClose on every render, and re-running the
  // effect below on each keystroke moved the focus while the user was typing.
  const close = useRef(onClose)
  useEffect(() => { close.current = onClose })
  useEffect(() => {
    if (!open) return
    const prev = document.activeElement as HTMLElement | null
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close.current()
      if (e.key === 'Tab' && ref.current) {
        const f = Array.from(ref.current.querySelectorAll<HTMLElement>('button, [href], input, select, textarea, [tabindex]'))
          .filter((e) => e.tabIndex >= 0 && !e.matches(':disabled'))
        if (!f.length) return
        const first = f[0], last = f[f.length - 1]
        if (e.shiftKey && document.activeElement === first) { last.focus(); e.preventDefault() }
        else if (!e.shiftKey && document.activeElement === last) { first.focus(); e.preventDefault() }
      }
    }
    document.addEventListener('keydown', onKey)
    window.setTimeout(() => (ref.current?.querySelector<HTMLElement>('input, textarea') ?? ref.current?.querySelector<HTMLElement>('button'))?.focus(), 10)
    return () => { document.removeEventListener('keydown', onKey); prev?.focus() }
  }, [open])
  if (!open) return null
  return (
    <div className="overlay" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <div ref={ref} role="dialog" aria-modal="true" aria-label={title} className="rise w-full rounded-lg bg-surface" style={{ maxWidth: width, boxShadow: 'var(--shadow)' }}>
        <header className="flex items-center justify-between px-4 h-11 border-b border-line">
          <h2 className="text-[14px] font-medium">{title}</h2>
          <button onClick={onClose} className="text-fg-3 hover:text-fg p-1 rounded" aria-label="Close"><X size={15} /></button>
        </header>
        <div className="p-4 max-h-[70vh] overflow-auto">{children}</div>
        {footer && <footer className="flex justify-end gap-2 px-4 py-3 border-t border-line">{footer}</footer>}
      </div>
    </div>
  )
}

// ------------------------------------------------------------------ Menu (dropdown)
export function Menu({ trigger, children, align = 'left', label, className }: { trigger: (p: { open: boolean; toggle: () => void }) => ReactNode; children: (close: () => void) => ReactNode; align?: 'left' | 'right'; label: string; className?: string }) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const onDoc = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false) }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { setOpen(false); ref.current?.querySelector<HTMLElement>('button')?.focus() }
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        const items = Array.from(ref.current?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])
        const i = items.indexOf(document.activeElement as HTMLElement)
        const n = e.key === 'ArrowDown' ? (i + 1) % items.length : (i - 1 + items.length) % items.length
        items[n]?.focus()
        e.preventDefault()
      }
    }
    document.addEventListener('mousedown', onDoc)
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('mousedown', onDoc); document.removeEventListener('keydown', onKey) }
  }, [open])
  return (
    <div ref={ref} className={cx('relative', className)}>
      {trigger({ open, toggle: () => setOpen((o) => !o) })}
      {open && (
        <div role="menu" aria-label={label} className={cx('rise absolute z-40 mt-1 min-w-[220px] rounded-md bg-surface py-1', align === 'right' ? 'right-0' : 'left-0')} style={{ boxShadow: 'var(--shadow)' }}>
          {children(() => setOpen(false))}
        </div>
      )}
    </div>
  )
}

export function MenuItem({ children, onSelect, active, icon, hint }: { children: ReactNode; onSelect: () => void; active?: boolean; icon?: ReactNode; hint?: ReactNode }) {
  return (
    <button role="menuitem" onClick={onSelect} className={cx('flex w-full items-center gap-2 px-3 h-8 text-left text-[13px] hover:bg-surface-2 focus:bg-surface-2 outline-none', active ? 'text-fg' : 'text-fg-2')}>
      {icon && <span className="text-fg-3">{icon}</span>}
      <span className="flex-1 truncate">{children}</span>
      {hint && <span className="text-fg-3 text-[11px]">{hint}</span>}
    </button>
  )
}

// ------------------------------------------------------------------ Segmented / inputs
export function Segmented<T extends string>({ value, options, onChange, label }: { value: T; options: { id: T; label: ReactNode; count?: number }[]; onChange: (v: T) => void; label: string }) {
  return (
    <div role="radiogroup" aria-label={label} onKeyDown={(e) => {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key]
      if (!step) return
      e.preventDefault()
      const i = (options.findIndex((o) => o.id === value) + step + options.length) % options.length
      onChange(options[i].id)
      e.currentTarget.querySelectorAll<HTMLElement>('[role="radio"]')[i]?.focus()
    }} className="inline-flex h-8 items-center rounded-md border border-line bg-surface p-0.5">
      {options.map((o) => (
        <button key={o.id} role="radio" aria-checked={value === o.id} tabIndex={value === o.id ? 0 : -1} onClick={() => onChange(o.id)}
          className={cx('h-full px-2.5 rounded text-[12px] inline-flex items-center gap-1.5 transition-colors', value === o.id ? 'bg-surface-3 text-fg' : 'text-fg-2 hover:text-fg')}>
          {o.label}
          {o.count != null && <span className="text-fg-3 tabular-nums">{o.count}</span>}
        </button>
      ))}
    </div>
  )
}

export const inputCls = 'h-8 w-full rounded-md border border-line-strong bg-surface px-2.5 text-[13px] text-fg placeholder:text-fg-3 outline-none focus:border-accent transition-colors'

export function Field({ label, hint, children, htmlFor }: { label: string; hint?: ReactNode; children: ReactNode; htmlFor?: string }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block text-[12px] font-medium text-fg">{label}</label>
      {children}
      {hint && <p className="text-[12px] text-fg-3">{hint}</p>}
    </div>
  )
}

export function Toggle({ checked, onChange, label, id }: { checked: boolean; onChange: (v: boolean) => void; label: string; id?: string }) {
  return (
    <button id={id} role="switch" aria-checked={checked} aria-label={label} onClick={() => onChange(!checked)}
      className={cx('relative h-[18px] w-8 rounded-full border transition-colors shrink-0', checked ? 'bg-accent border-accent' : 'bg-surface-3 border-line-strong')}>
      <span className={cx('absolute top-[1px] size-[14px] rounded-full bg-[var(--surface)] transition-transform', checked ? 'translate-x-[15px]' : 'translate-x-[1px]')} />
    </button>
  )
}

// ------------------------------------------------------------------ Toasts
export function Toasts() {
  const { toasts, dismiss } = useApp()
  return (
    <div className="fixed bottom-4 right-4 z-[60] flex w-[340px] max-w-[calc(100vw-2rem)] flex-col gap-2" aria-live="polite">
      {toasts.map((t) => (
        <div key={t.id} className="rise flex items-start gap-2.5 rounded-md bg-surface px-3 py-2.5" style={{ boxShadow: 'var(--shadow)' }}>
          {t.tone === 'ok' ? <CheckCircle2 size={15} className="mt-0.5 text-accent" /> : t.tone === 'error' ? <CircleAlert size={15} className="mt-0.5 text-critical" /> : <Info size={15} className="mt-0.5 text-low" />}
          <div className="flex-1 min-w-0">
            <p className="font-medium">{t.title}</p>
            {t.body && <p className="text-fg-2 text-[12px] break-words">{t.body}</p>}
          </div>
          <button onClick={() => dismiss(t.id)} className="text-fg-3 hover:text-fg" aria-label="Dismiss"><X size={14} /></button>
        </div>
      ))}
    </div>
  )
}

// ------------------------------------------------------------------ Tooltip (CSS-free, accessible)
export function Tip({ text, children }: { text: string; children: ReactNode }) {
  const [show, setShow] = useState(false)
  return (
    <span className="relative inline-flex" onMouseEnter={() => setShow(true)} onMouseLeave={() => setShow(false)} onFocus={() => setShow(true)} onBlur={() => setShow(false)}>
      {children}
      {show && (
        <span role="tooltip" className="pointer-events-none absolute left-full top-1/2 z-50 ml-2 -translate-y-1/2 whitespace-nowrap rounded bg-surface-3 px-2 py-1 text-[12px] text-fg" style={{ boxShadow: 'var(--shadow)' }}>
          {text}
        </span>
      )}
    </span>
  )
}

export function Kbd({ children }: { children: ReactNode }) {
  return <kbd className="inline-flex h-[18px] min-w-[18px] items-center justify-center rounded border border-line px-1 text-[10px] text-fg-3">{children}</kbd>
}
