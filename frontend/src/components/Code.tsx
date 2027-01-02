import { useEffect, useRef, type ReactNode } from 'react'
import type { DiffLine } from '../lib/api'
import { cx } from '../lib/format'

// Small, dependency-free highlighter for the formats Keyweft reads. It only
// produces React text nodes, never HTML strings, so content cannot inject markup.

const TOKEN_RE = /(\$\{\{[^}]*\}\}|\$\{[^}]*\}|\$[A-Za-z_][A-Za-z0-9_]*|"(?:[^"\\]|\\.)*"|'[^']*'|•+)/g
const DOCKER_KW = /^(\s*)(FROM|ARG|ENV|RUN|COPY|ADD|WORKDIR|EXPOSE|CMD|ENTRYPOINT|USER|LABEL|VOLUME|HEALTHCHECK|SHELL|ONBUILD|STOPSIGNAL)\b/i

function inline(text: string, keyBase: string): ReactNode[] {
  const out: ReactNode[] = []
  let last = 0
  let i = 0
  for (const m of text.matchAll(TOKEN_RE)) {
    const idx = m.index ?? 0
    if (idx > last) out.push(text.slice(last, idx))
    const t = m[0]
    const cls = t.startsWith('$') ? 'tok-var' : t.startsWith('•') ? 'tok-mask' : 'tok-str'
    if (cls === 'tok-str' && t.length > 2 && /\$|•/.test(t.slice(1, -1))) {
      // Highlight inside the quotes only; recursing on the whole token would match it again forever.
      const q = t[0]
      out.push(<span key={`${keyBase}-${i++}`} className="tok-str">{q}{inline(t.slice(1, -1), `${keyBase}-s${i}`)}{q}</span>)
    } else out.push(<span key={`${keyBase}-${i++}`} className={cls}>{t}</span>)
    last = idx + t.length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

export function highlight(line: string, kind: string, key: string): ReactNode {
  const trimmed = line.trimStart()
  if (trimmed.startsWith('#')) return <span className="tok-comment">{line}</span>
  if (kind === 'dotenv') {
    const m = line.match(/^(\s*(?:export\s+)?)([A-Za-z_][A-Za-z0-9_.-]*)(\s*=)(.*)$/)
    if (m) return <>{m[1]}<span className="tok-key">{m[2]}</span><span className="tok-punct">{m[3]}</span>{inline(m[4], key)}</>
    return line
  }
  if (kind === 'dockerfile') {
    const m = line.match(DOCKER_KW)
    if (m) return <>{m[1]}<span className="tok-kw">{m[2]}</span>{inline(line.slice(m[0].length), key)}</>
    return inline(line, key)
  }
  // YAML family
  const m = line.match(/^(\s*-?\s*)([A-Za-z0-9_.<>"'/-][^:#]*?)(:)(\s|$)(.*)$/)
  if (m && !m[2].includes('=') && !m[2].startsWith('"$')) {
    return <>{m[1]}<span className="tok-key">{m[2]}</span><span className="tok-punct">{m[3]}</span>{m[4]}{inline(m[5], key)}</>
  }
  return inline(line, key)
}

export function CodeView({ lines, kind, highlightLines = [], scrollTo, className }: { lines: string[]; kind: string; highlightLines?: number[]; scrollTo?: number; className?: string }) {
  const ref = useRef<HTMLDivElement>(null)
  const hl = new Set(highlightLines)
  useEffect(() => {
    if (!scrollTo || !ref.current) return
    const row = ref.current.querySelector<HTMLElement>(`[data-line="${scrollTo}"]`)
    if (row) ref.current.scrollTop = Math.max(0, row.offsetTop - ref.current.clientHeight / 3)
  }, [scrollTo, lines])
  return (
    <div ref={ref} tabIndex={0} role="region" aria-label="File contents" className={cx('overflow-auto', className)}>
      <table className="code w-full border-collapse">
        <tbody>
          {lines.map((l, i) => (
            <tr key={i} data-line={i + 1} className={hl.has(i + 1) ? 'hl' : undefined}>
              <td className="ln">{i + 1}</td>
              <td className="tx">{highlight(l, kind, `l${i}`)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function DiffView({ diff, kind }: { diff: DiffLine[]; kind: string }) {
  return (
    <div tabIndex={0} role="region" aria-label="Proposed change" className="overflow-auto rounded-md border border-line bg-surface-2">
      <table className="code w-full border-collapse">
        <tbody>
          {diff.map((d, i) => d.op === '…' ? (
            <tr key={i}><td className="ln">⋯</td><td className="ln" /><td className="tx text-fg-3"> </td></tr>
          ) : (
            <tr key={i} className={d.op === '+' ? 'add' : d.op === '-' ? 'del' : undefined}>
              <td className="ln">{d.old ?? ''}</td>
              <td className="ln">{d.new ?? ''}</td>
              <td className="tx"><span className={cx('inline-block w-4 select-none', d.op === '+' ? 'text-accent' : d.op === '-' ? 'text-critical' : 'text-fg-3')}>{d.op}</span>{highlight(d.text, kind, `d${i}`)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
