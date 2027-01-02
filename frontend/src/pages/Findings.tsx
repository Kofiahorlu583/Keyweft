import { ArrowDownUp, Download, Filter, Search, X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { PageHeader } from '../components/AppShell'
import { Badge, Button, Empty, ErrorNote, Loading, Menu, MenuItem, Segmented, SevBadge, SEV_LABEL, SevDot, StatusBadge, sevVar } from '../components/ui'
import { api, CATEGORIES, categoryLabel, SEVERITIES, type Severity } from '../lib/api'
import { ago, cx, plural } from '../lib/format'
import { useApp, useData } from '../lib/state'
import { NoProject } from './Overview'

const SORTS = [
  { id: 'severity', label: 'Severity' }, { id: 'last_seen', label: 'Last detected' },
  { id: 'first_seen', label: 'First detected' }, { id: 'variable', label: 'Variable' }, { id: 'category', label: 'Category' },
]

export function Findings() {
  const { project } = useApp()
  const nav = useNavigate()
  const [params, setParams] = useSearchParams()
  const wanted = params.get('status') ?? 'open'
  const status = ['open', 'resolved', 'ignored', 'all'].includes(wanted) ? wanted : 'open'
  const severity = (params.get('severity') ?? '').split(',').filter((s) => SEVERITIES.includes(s as Severity)) as Severity[]
  const category = (params.get('category') ?? '').split(',').filter(Boolean)
  const q = params.get('q') ?? ''
  const file = params.get('file') ?? ''
  const sort = params.get('sort') ?? 'severity'
  const dir = params.get('dir') ?? (sort === 'last_seen' || sort === 'first_seen' ? 'desc' : 'asc')
  const [qDraft, setQDraft] = useState(q)
  useEffect(() => setQDraft(q), [q])

  const set = (k: string, v: string | null) => {
    const next = new URLSearchParams(params)
    if (v) next.set(k, v); else next.delete(k)
    setParams(next, { replace: true })
  }
  useEffect(() => {
    const t = window.setTimeout(() => { if (qDraft !== q) set('q', qDraft || null) }, 200)
    return () => window.clearTimeout(t)
  }, [qDraft]) // eslint-disable-line react-hooks/exhaustive-deps

  const query = useMemo(() => {
    const o: Record<string, string> = { status, sort, dir }
    if (severity.length) o.severity = severity.join(',')
    if (category.length) o.category = category.join(',')
    if (q) o.q = q
    if (file) o.file = file
    return o
  }, [status, severity.join(), category.join(), q, file, sort, dir]) // eslint-disable-line react-hooks/exhaustive-deps

  const { data, error, loading, reload } = useData(() => project ? api.findings(project.id, query) : null, [project?.id, JSON.stringify(query)])
  const counts = project?.finding_counts
  if (!project) return <NoProject />

  const toggleSev = (s: Severity) => set('severity', (severity.includes(s) ? severity.filter((x) => x !== s) : [...severity, s]).join(',') || null)
  const anyFilter = severity.length || category.length || q || file

  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Findings" description="Every inconsistency the engine found, with the evidence behind it."
        actions={
          <Menu label="Export" align="right" trigger={({ toggle }) => <Button onClick={toggle} icon={<Download size={13} />}>Export</Button>}>
            {(close) => (['json', 'csv', 'md'] as const).map((f) => (
              <MenuItem key={f} onSelect={() => { close(); window.location.href = api.exportUrl(project.id, f, status) }} hint="redacted">
                {f === 'md' ? 'Markdown' : f.toUpperCase()} · {status} findings
              </MenuItem>
            ))}
          </Menu>
        }>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <Segmented label="Status" value={status} onChange={(v) => set('status', v === 'open' ? null : v)}
            options={[{ id: 'open', label: 'Open', count: counts?.open }, { id: 'resolved', label: 'Resolved', count: counts?.resolved },
              { id: 'ignored', label: 'Ignored', count: counts?.ignored }, { id: 'all', label: 'All' }]} />
          <div className="flex items-center gap-1" role="group" aria-label="Severity filter">
            {SEVERITIES.map((s) => (
              <button key={s} onClick={() => toggleSev(s)} aria-pressed={severity.includes(s)}
                className={cx('inline-flex h-8 items-center gap-1.5 rounded-md border px-2 text-[12px] transition-colors',
                  severity.includes(s) ? 'border-line-strong bg-surface-3 text-fg' : 'border-line text-fg-2 hover:text-fg')}>
                <SevDot s={s} />{SEV_LABEL[s]}
              </button>
            ))}
          </div>
          <Menu label="Category" trigger={({ toggle }) => (
            <Button onClick={toggle} icon={<Filter size={13} />}>{category.length ? `${category.length} categories` : 'Category'}</Button>
          )}>
            {() => CATEGORIES.map((c) => (
              <MenuItem key={c.id} active={category.includes(c.id)} hint={category.includes(c.id) ? '✓' : undefined}
                onSelect={() => set('category', (category.includes(c.id) ? category.filter((x) => x !== c.id) : [...category, c.id]).join(',') || null)}>
                {c.label}
              </MenuItem>
            ))}
          </Menu>
          <div className="relative w-full sm:w-[240px]">
            <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-fg-3" />
            <input value={qDraft} onChange={(e) => setQDraft(e.target.value)} placeholder="Filter by variable or text" aria-label="Filter findings"
              className="h-8 w-full rounded-md border border-line bg-surface pl-8 pr-2 text-[13px] outline-none focus:border-line-strong placeholder:text-fg-3" />
          </div>
          <Menu label="Sort" align="right" trigger={({ toggle }) => (
            <Button onClick={toggle} variant="ghost" icon={<ArrowDownUp size={13} />}>{SORTS.find((s) => s.id === sort)?.label}</Button>
          )}>
            {(close) => SORTS.map((s) => (
              <MenuItem key={s.id} active={sort === s.id} hint={sort === s.id ? (dir === 'asc' ? '↑' : '↓') : undefined}
                onSelect={() => { const n = new URLSearchParams(params); n.set('sort', s.id); n.set('dir', sort === s.id && dir === 'asc' ? 'desc' : sort === s.id ? 'asc' : (s.id.endsWith('seen') ? 'desc' : 'asc')); setParams(n, { replace: true }); close() }}>
                {s.label}
              </MenuItem>
            ))}
          </Menu>
          {file && <Badge className="!h-8 !px-2"><span className="mono">{file}</span><button aria-label="Clear file filter" onClick={() => set('file', null)}><X size={12} /></button></Badge>}
          {anyFilter ? <Button variant="ghost" size="sm" onClick={() => setParams(status !== 'open' ? { status } : {}, { replace: true })}>Clear filters</Button> : null}
        </div>
      </PageHeader>

      <div className="min-h-0 flex-1 overflow-auto">
        {error ? <div className="p-6"><ErrorNote message={error} onRetry={reload} /></div>
          : loading && !data ? <Loading label="Loading findings" />
          : !data || data.length === 0 ? (
            project.last_scan_id
              ? <Empty title={anyFilter ? 'No findings match these filters' : status === 'open' ? 'No open findings' : `No ${status} findings`}
                  body={anyFilter ? 'Try removing a filter.' : status === 'open' ? 'Configuration is consistent across every scanned file.' : undefined} />
              : <Empty title="No scan yet" body="Run a scan to detect configuration drift." />
          ) : (
            <table className="table">
              <thead>
                <tr>
                  <th className="w-[96px]">Severity</th><th>Finding</th><th className="hidden lg:table-cell">Category</th>
                  <th className="hidden xl:table-cell">Files</th><th className="hidden 2xl:table-cell text-right">Confidence</th>
                  <th className="hidden md:table-cell">Last detected</th><th>Status</th>
                </tr>
              </thead>
              <tbody>
                {data.map((f) => (
                  <tr key={f.id} className="row-link sev-rule" style={{ ['--sev' as string]: sevVar(f.severity) }} onClick={() => nav(`/app/findings/${f.id}`)}>
                    <td><SevBadge s={f.severity} /></td>
                    <td className="py-1.5 min-w-[260px]">
                      <Link to={`/app/findings/${f.id}`} onClick={(e) => e.stopPropagation()} className="block font-medium text-fg hover:underline underline-offset-2">{f.title}</Link>
                      <span className="text-[12px] text-fg-3"><span className="mono">{f.variable}</span> · {f.rule}</span>
                    </td>
                    <td className="hidden lg:table-cell text-fg-2 whitespace-nowrap">{categoryLabel(f.category)}</td>
                    <td className="hidden xl:table-cell">
                      <div className="flex flex-wrap gap-1 max-w-[320px]">
                        {f.affected_files.slice(0, 3).map((p) => <span key={p} className="var !text-[11px] text-fg-2">{p.split('/').pop()}</span>)}
                        {f.affected_files.length > 3 && <span className="text-fg-3 text-[11px]">+{f.affected_files.length - 3}</span>}
                      </div>
                    </td>
                    <td className="hidden 2xl:table-cell text-right tabular-nums text-fg-2">{f.confidence != null ? `${Math.round(f.confidence * 100)}%` : <span className="text-fg-3">—</span>}</td>
                    <td className="hidden md:table-cell text-fg-2 whitespace-nowrap text-[12px]">{ago(f.last_seen)}</td>
                    <td><StatusBadge status={f.status} resolution={f.resolution} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
      </div>
      {data && data.length > 0 && <div className="border-t border-line px-6 py-2 text-[12px] text-fg-3">{plural(data.length, 'finding')}</div>}
    </div>
  )
}
