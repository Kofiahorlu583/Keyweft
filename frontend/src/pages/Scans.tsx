import { X } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { PageHeader } from '../components/AppShell'
import { Badge, Button, Empty, ErrorNote, Loading, Panel } from '../components/ui'
import { api, type Scan } from '../lib/api'
import { ago, bytes, duration, fileRoleLabel, stamp } from '../lib/format'
import { useApp, useData } from '../lib/state'
import { NoProject } from './Overview'

function StatusPill({ s }: { s: Scan['status'] }) {
  const c = { completed: 'var(--accent)', running: 'var(--low)', failed: 'var(--critical)', cancelled: 'var(--text-3)' }[s]
  return <span className="inline-flex items-center gap-1.5 text-[12px]"><span className="size-1.5 rounded-full" style={{ background: c }} />{s[0].toUpperCase() + s.slice(1)}</span>
}

function ScanDetail({ pid, sid, onClose }: { pid: string; sid: string; onClose: () => void }) {
  const { data: s, error, loading } = useData(() => api.scan(pid, sid, true), [pid, sid])
  return (
    <aside className="w-full xl:w-[420px] shrink-0 border-t xl:border-t-0 xl:border-l border-line bg-surface overflow-auto" aria-label="Scan details">
      <div className="panel-head sticky top-0 bg-surface z-[1]">
        <span className="font-medium">Scan <span className="mono text-fg-2">{sid.slice(4)}</span></span>
        <button onClick={onClose} aria-label="Close scan details" className="text-fg-3 hover:text-fg"><X size={14} /></button>
      </div>
      {error ? <div className="p-4"><ErrorNote message={error} /></div> : loading || !s ? <Loading /> : (
        <div className="space-y-4 p-4">
          <dl className="grid grid-cols-[110px_1fr] gap-y-1.5 text-[12px]">
            <dt className="text-fg-3">Status</dt><dd><StatusPill s={s.status} /></dd>
            <dt className="text-fg-3">Trigger</dt><dd>{s.trigger}</dd>
            <dt className="text-fg-3">Started</dt><dd>{stamp(s.started_at)}</dd>
            <dt className="text-fg-3">Duration</dt><dd>{duration(s.duration_ms)}</dd>
            {s.summary && <>
              <dt className="text-fg-3">Health</dt><dd>{s.summary.health} · consistency {s.summary.consistency}%</dd>
              <dt className="text-fg-3">Findings</dt><dd>{s.summary.findings} ({s.summary.new ?? 0} new, {s.summary.resolved ?? 0} resolved, {s.summary.suppressed} suppressed)</dd>
              <dt className="text-fg-3">Baseline</dt><dd className="mono">{s.summary.baseline.join(', ') || 'none'}</dd>
            </>}
            {s.error && <><dt className="text-fg-3">Error</dt><dd className="text-critical">{s.error}</dd></>}
          </dl>
          {s.files && s.files.length > 0 && (
            <Panel title={`Parsed files (${s.files.length})`}>
              {s.files.map((f) => (
                <div key={f.path} className="flex items-center gap-2 border-b border-line px-3 py-1.5 last:border-0">
                  <span className="mono text-[11px] flex-1 truncate">{f.path}</span>
                  <span className="text-[11px] text-fg-3">{fileRoleLabel(f.kind, f.role)} · {bytes(f.size)}</span>
                  {f.issues.some((i) => i.fatal) && <Badge tone="danger">error</Badge>}
                </div>
              ))}
            </Panel>
          )}
          {s.issues && s.issues.length > 0 && (
            <Panel title="Parse issues">
              {s.issues.map((i, k) => (
                <div key={k} className="border-b border-line px-3 py-2 last:border-0 text-[12px]">
                  <p className="mono text-[11px] text-fg-2">{i.file}{i.line ? `:${i.line}` : ''} {i.fatal && <Badge tone="danger">fatal</Badge>}</p>
                  <p>{i.message}</p>
                </div>
              ))}
            </Panel>
          )}
          {s.skipped && s.skipped.length > 0 && (
            <Panel title="Skipped">
              {s.skipped.map((k, i) => <div key={i} className="border-b border-line px-3 py-1.5 last:border-0 text-[12px]"><span className="mono text-[11px]">{k.path}</span> <span className="text-fg-3">· {k.reason}</span></div>)}
            </Panel>
          )}
        </div>
      )}
    </aside>
  )
}

export function Scans() {
  const { project, startScan, activeScan } = useApp()
  const [params, setParams] = useSearchParams()
  const sel = params.get('scan')
  const { data, error, loading, reload } = useData(() => project ? api.scans(project.id) : null, [project?.id])
  if (!project) return <NoProject />
  const running = activeScan?.status === 'running'
  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Scan history" description="Every scan of this project, what it parsed, and what changed."
        actions={<Button variant="primary" disabled={running} onClick={() => startScan()}>{running ? 'Scanning…' : 'Run scan'}</Button>} />
      <div className="flex min-h-0 flex-1 flex-col xl:flex-row">
        <div className="min-h-0 flex-1 overflow-auto">
          {error ? <div className="p-6"><ErrorNote message={error} onRetry={reload} /></div> : loading && !data ? <Loading /> : !data?.length ? <Empty title="No scans yet" /> : (
            <table className="table">
              <thead><tr><th>Status</th><th>Started</th><th className="hidden md:table-cell">Trigger</th><th className="text-right">Files</th><th className="text-right">Findings</th><th className="text-right hidden sm:table-cell">New</th><th className="text-right hidden sm:table-cell">Resolved</th><th className="text-right hidden md:table-cell">Health</th><th className="text-right hidden lg:table-cell">Duration</th></tr></thead>
              <tbody>
                {data.map((s) => (
                  <tr key={s.id} className={'row-link' + (sel === s.id ? ' bg-surface-2' : '')} onClick={() => setParams({ scan: s.id }, { replace: true })}>
                    <td><StatusPill s={s.status} /></td>
                    <td className="text-[12px] whitespace-nowrap"><button className="hover:underline underline-offset-2" aria-label={`Scan details, ${stamp(s.started_at)}`} aria-expanded={sel === s.id}>{stamp(s.started_at)}</button> <span className="text-fg-3">· {ago(s.started_at)}</span></td>
                    <td className="hidden md:table-cell text-fg-2">{s.trigger}</td>
                    <td className="text-right tabular-nums">{s.summary?.files ?? '—'}</td>
                    <td className="text-right tabular-nums">{s.summary?.findings ?? '—'}</td>
                    <td className="text-right tabular-nums hidden sm:table-cell">{s.status === 'completed' ? s.new_findings : '—'}</td>
                    <td className="text-right tabular-nums hidden sm:table-cell">{s.status === 'completed' ? s.resolved_findings : '—'}</td>
                    <td className="text-right tabular-nums hidden md:table-cell">{s.summary?.health ?? '—'}</td>
                    <td className="text-right tabular-nums hidden lg:table-cell text-fg-2">{duration(s.duration_ms)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        {sel && <ScanDetail pid={project.id} sid={sel} onClose={() => setParams({}, { replace: true })} />}
      </div>
    </div>
  )
}
