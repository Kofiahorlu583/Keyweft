import { ArrowLeft, Check, CircleSlash, EyeOff, FileCode2, RefreshCw, RotateCcw, ShieldCheck, Undo2, Wand2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { CodeView, DiffView } from '../components/Code'
import { Weave } from '../components/Logo'
import { Badge, Button, Dialog, Empty, ErrorNote, Field, inputCls, Loading, Panel, Segmented, SevBadge, StatusBadge } from '../components/ui'
import { api, ApiError, categoryLabel, type FileView, type Finding, type FixPreview } from '../lib/api'
import { ago, cx, stamp } from '../lib/format'
import { useApp, useData } from '../lib/state'

function FilePane({ pid, path, lines: hl }: { pid: string; path: string; lines: number[] }) {
  const { version } = useApp()
  const [view, setView] = useState<FileView | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => {
    setErr(null)
    api.viewFile(pid, path).then(setView).catch((e) => setErr(e instanceof ApiError ? e.message : 'Could not load file'))
  }, [pid, path, version])
  return (
    <div className="panel flex min-w-0 flex-col overflow-hidden">
      <div className="panel-head !min-h-9 !py-1.5">
        <span className="flex items-center gap-2 min-w-0"><FileCode2 size={13} className="text-fg-3 shrink-0" /><span className="mono text-[12px] truncate">{path}</span></span>
        <span className="flex items-center gap-2 text-[11px] text-fg-3 whitespace-nowrap">
          {view?.fully_masked && <Badge title="Real environment file: every value is masked">values masked</Badge>}
          {hl.length > 0 ? `line ${hl.join(', ')}` : 'not present'}
        </span>
      </div>
      {err ? <div className="p-3"><ErrorNote message={err} /></div> : !view ? <div className="py-10 grid place-items-center"><Weave size={18} /></div> : (
        <CodeView lines={view.lines} kind={view.kind} highlightLines={hl} scrollTo={hl[0]} className="max-h-[360px] bg-surface" />
      )}
      {view && hl.length === 0 && (
        <p className="border-t border-line px-3 py-2 text-[12px] text-fg-3">The variable does not appear in this file. That absence is what the finding is about.</p>
      )}
    </div>
  )
}

function FixDialog({ open, onClose, f, pid }: { open: boolean; onClose: () => void; f: Finding; pid: string }) {
  const { watchScan, toast, bump } = useApp()
  const [preview, setPreview] = useState<FixPreview | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [ack, setAck] = useState(false)
  useEffect(() => {
    if (!open) return
    setPreview(null); setErr(null); setAck(false)
    api.previewFix(pid, f.id).then(setPreview).catch((e) => setErr(e instanceof ApiError ? e.message : 'Preview failed'))
  }, [open, pid, f.id])
  const apply = async () => {
    if (!preview) return
    setBusy(true)
    try {
      const r = await api.applyFix(pid, preview.proposal_id)
      toast({ tone: 'ok', title: 'Change applied', body: `${r.file} updated · backup stored · rescanning` })
      if (r.rescan_id) watchScan(pid, r.rescan_id)
      bump()
      onClose()
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : 'Apply failed')
    } finally { setBusy(false) }
  }
  return (
    <Dialog open={open} onClose={onClose} title="Review proposed change" width={720}
      footer={<>
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" disabled={!preview || !ack || busy} onClick={apply} icon={<Check size={13} />}>{busy ? 'Applying…' : 'Approve and apply'}</Button>
      </>}>
      {err && <div className="mb-3"><ErrorNote message={err} /></div>}
      {!preview && !err && <Loading label="Generating preview" />}
      {preview && (
        <div className="space-y-3">
          <p className="text-fg">{preview.summary}</p>
          <p className="text-[12px] text-fg-3">File <span className="mono text-fg-2">{preview.file}</span> · sha256 {preview.before_sha}… at preview time</p>
          <DiffView diff={preview.diff} kind={preview.file.includes('.env') ? 'dotenv' : 'yaml'} />
          <ul className="space-y-1 text-[12px] text-fg-2">
            {preview.notes.map((n) => <li key={n} className="flex gap-2"><ShieldCheck size={13} className="mt-0.5 text-accent shrink-0" />{n}</li>)}
            <li className="flex gap-2"><ShieldCheck size={13} className="mt-0.5 text-accent shrink-0" />If the file changes before you apply, Keyweft refuses and asks you to review again.</li>
          </ul>
          <label className="flex items-start gap-2 rounded-md border border-line p-2.5 cursor-pointer">
            <input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} className="mt-0.5 accent-[var(--accent)]" />
            <span>I reviewed this diff and approve writing it to <span className="mono">{preview.file}</span>.</span>
          </label>
        </div>
      )}
    </Dialog>
  )
}

function IgnoreDialog({ open, onClose, f, pid, onDone }: { open: boolean; onClose: () => void; f: Finding; pid: string; onDone: () => void }) {
  const { toast } = useApp()
  const [note, setNote] = useState('')
  const [scope, setScope] = useState<'none' | 'rule_variable' | 'variable'>('none')
  const [busy, setBusy] = useState(false)
  const submit = async () => {
    setBusy(true)
    try {
      const r = await api.setStatus(pid, f.id, { status: 'ignored', note, exclude_scope: scope })
      toast({ tone: 'info', title: 'Finding ignored', body: r.exclusion ? 'Exclusion rule saved. Future scans will suppress matching findings.' : undefined })
      onDone(); onClose()
    } catch (e) { toast({ tone: 'error', title: 'Could not ignore', body: e instanceof Error ? e.message : undefined }) }
    finally { setBusy(false) }
  }
  return (
    <Dialog open={open} onClose={onClose} title="Ignore finding"
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" disabled={busy} onClick={submit}>Ignore</Button></>}>
      <div className="space-y-4">
        <Field label="Reason" hint="Saved in the audit log. Helps teammates understand why." htmlFor="ign-note">
          <textarea id="ign-note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} rows={3} placeholder="e.g. Only read by the nightly cron container, which uses its own env file"
            className={cx(inputCls, 'h-auto py-2 resize-none')} />
        </Field>
        <div className="space-y-1.5">
          <p className="text-[12px] font-medium">Scope</p>
          {([['none', 'This finding only', 'Ignored until you reopen it. Other findings are unaffected.'],
            ['rule_variable', `Rule ${f.rule} for ${f.variable}`, 'Adds an exclusion rule. Future scans suppress this rule for this variable.'],
            ['variable', `Every rule for ${f.variable}`, 'Adds an exclusion rule for all findings about this variable.']] as const).map(([id, label, hint]) => (
            <label key={id} className={cx('flex cursor-pointer gap-2.5 rounded-md border p-2.5', scope === id ? 'border-line-strong bg-surface-2' : 'border-line')}>
              <input type="radio" name="scope" checked={scope === id} onChange={() => setScope(id)} className="mt-0.5 accent-[var(--accent)]" />
              <span><span className="block">{label}</span><span className="text-[12px] text-fg-3">{hint}</span></span>
            </label>
          ))}
        </div>
      </div>
    </Dialog>
  )
}

export function FindingDetail() {
  const { id = '' } = useParams()
  const { project, startScan, activeScan, toast, bump, watchScan } = useApp()
  const nav = useNavigate()
  const { data: f, error, loading, reload } = useData(() => project ? api.finding(project.id, id) : Promise.resolve(null), [project?.id, id])
  const [fixOpen, setFixOpen] = useState(false)
  const [ignoreOpen, setIgnoreOpen] = useState(false)
  const [mobilePane, setMobilePane] = useState(0)

  const files = useMemo(() => {
    if (!f) return []
    return f.affected_files.map((p) => ({ path: p, lines: [...new Set(f.locations.filter((l) => l.file === p && l.line > 0).map((l) => l.line))].sort((a, b) => a - b) }))
  }, [f])

  if (!project) return null
  if (error) return <div className="p-6"><ErrorNote message={error} onRetry={reload} /></div>
  if (loading && !f) return <Loading label="Loading finding" />
  if (!f) return <Empty title="Finding not found" action={<Button onClick={() => nav('/app/findings')}>Back to findings</Button>} />

  const setStatus = async (status: 'open' | 'resolved') => {
    try {
      await api.setStatus(project.id, f.id, { status })
      toast({ tone: 'ok', title: status === 'resolved' ? 'Marked as resolved' : 'Reopened', body: status === 'resolved' ? 'It will reopen as “regressed” if the next scan still detects it.' : undefined })
      bump()
    } catch (e) { toast({ tone: 'error', title: 'Update failed', body: e instanceof Error ? e.message : undefined }) }
  }
  const undo = async (rid: string) => {
    try {
      const r = await api.undoFix(project.id, rid)
      toast({ tone: 'ok', title: 'Change undone', body: 'Original file restored from backup · rescanning' })
      if (r.rescan_id) watchScan(project.id, r.rescan_id)
      bump()
    } catch (e) { toast({ tone: 'error', title: 'Undo refused', body: e instanceof Error ? e.message : undefined }) }
  }
  const running = activeScan?.status === 'running'
  const shown = files.slice(0, 2)

  return (
    <div>
      <div className="border-b border-line px-4 md:px-6 pt-4 pb-4">
        <Link to="/app/findings" className="inline-flex items-center gap-1 text-[12px] text-fg-3 hover:text-fg"><ArrowLeft size={12} /> Findings</Link>
        <div className="mt-2 flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <SevBadge s={f.severity} />
              <Badge>{categoryLabel(f.category)}</Badge>
              <StatusBadge status={f.status} resolution={f.resolution} />
              {f.confidence != null && <Badge title="How sure the engine is">{Math.round(f.confidence * 100)}% confidence</Badge>}
            </div>
            <h1 className="mt-2 text-[18px] font-semibold tracking-[-0.01em]">{f.title}</h1>
            <p className="mt-0.5 text-[12px] text-fg-3">First detected {stamp(f.first_seen)} · last detected {ago(f.last_seen)} · <span className="mono">{f.rule}</span></p>
          </div>
          <div className="flex flex-wrap gap-2">
            {f.status === 'open' ? <>
              <Button icon={<EyeOff size={13} />} onClick={() => setIgnoreOpen(true)}>Ignore</Button>
              <Button icon={<Check size={13} />} onClick={() => setStatus('resolved')}>Mark resolved</Button>
            </> : <Button icon={<RotateCcw size={13} />} onClick={() => setStatus('open')}>Reopen</Button>}
            <Button icon={<RefreshCw size={13} className={running ? 'animate-spin' : ''} />} disabled={running} onClick={() => startScan()}>Re-scan</Button>
          </div>
        </div>
      </div>

      <div className="grid gap-4 p-4 md:p-6 xl:grid-cols-[1fr_320px]">
        <div className="min-w-0 space-y-4">
          <Panel title="What Keyweft found" bodyClass="p-4 space-y-3">
            <p className="text-[14px] leading-relaxed text-fg">{f.explanation}</p>
            <div className="rounded-md border border-line bg-surface-2 px-3 py-2.5">
              <p className="label mb-1">Why it matters</p>
              <p className="text-fg-2">{f.impact}</p>
            </div>
          </Panel>

          <section aria-label="Affected configuration">
            <div className="mb-2 flex items-center justify-between">
              <h2 className="text-[13px] font-medium">Affected configuration</h2>
              {shown.length > 1 && <div className="md:hidden"><Segmented label="File" value={String(mobilePane)} onChange={(v) => setMobilePane(Number(v))}
                options={shown.map((s, i) => ({ id: String(i), label: s.path.split('/').pop() }))} /></div>}
            </div>
            {files.length === 0 ? <p className="text-fg-3">This finding concerns the project as a whole.</p> : (
              <div className={cx('grid gap-3', shown.length > 1 && 'md:grid-cols-2')}>
                {shown.map((s, i) => (
                  <div key={s.path} className={cx(i !== mobilePane && 'hidden md:block', 'min-w-0')}>
                    <FilePane pid={project.id} path={s.path} lines={s.lines} />
                  </div>
                ))}
              </div>
            )}
            {files.length > 2 && (
              <div className="mt-3 grid gap-3">{files.slice(2).map((s) => <FilePane key={s.path} pid={project.id} path={s.path} lines={s.lines} />)}</div>
            )}
          </section>

          <Panel title="Suggested remediation" bodyClass="p-4 space-y-3">
            <p className="text-fg">{f.remediation}</p>
            {f.fix ? (
              <div className="flex flex-wrap items-center gap-3 rounded-md border border-line px-3 py-2.5">
                <Wand2 size={14} className="text-accent" />
                <span className="flex-1 min-w-[200px]">{f.fix.summary}</span>
                <Button variant="primary" disabled={f.status !== 'open'} onClick={() => setFixOpen(true)}>Preview change</Button>
              </div>
            ) : (
              <p className="flex items-center gap-2 text-[12px] text-fg-3"><CircleSlash size={13} />No automatic change is offered. This fix needs a human decision.</p>
            )}
            {f.remediations && f.remediations.length > 0 && (
              <div className="border-t border-line pt-3">
                <p className="label mb-2">Change history</p>
                {f.remediations.map((r) => (
                  <div key={r.id} className="flex items-center gap-3 py-1 text-[12px]">
                    <span className={cx('size-1.5 rounded-full', r.status === 'applied' ? 'bg-accent' : 'bg-fg-3')} />
                    <span className="flex-1">{r.summary} <span className="text-fg-3">· {ago(r.created_at)} · {r.status}</span></span>
                    {r.status === 'applied' && <Button size="sm" variant="ghost" icon={<Undo2 size={12} />} onClick={() => undo(r.id)}>Undo</Button>}
                  </div>
                ))}
              </div>
            )}
          </Panel>
        </div>

        <aside className="space-y-4 min-w-0">
          <Panel title="Details" bodyClass="p-4">
            <dl className="grid grid-cols-[96px_1fr] gap-y-2 text-[12px]">
              <dt className="text-fg-3">Variable</dt><dd><span className="var">{f.variable}</span></dd>
              <dt className="text-fg-3">Category</dt><dd>{categoryLabel(f.category)}</dd>
              <dt className="text-fg-3">Environment</dt><dd>{f.environment || '—'}</dd>
              <dt className="text-fg-3">Confidence</dt><dd>{f.confidence != null ? `${Math.round(f.confidence * 100)}%` : 'Deterministic'}</dd>
              <dt className="text-fg-3">First seen</dt><dd>{stamp(f.first_seen)}</dd>
              <dt className="text-fg-3">Last seen</dt><dd>{stamp(f.last_seen)}</dd>
              <dt className="text-fg-3">Fingerprint</dt><dd className="mono text-fg-2">{f.fingerprint}</dd>
              {f.status_note && <><dt className="text-fg-3">Note</dt><dd>{f.status_note}</dd></>}
            </dl>
          </Panel>
          <Panel title="Why this was flagged" bodyClass="p-2">
            <ol className="space-y-0.5">
              {f.evidence.map((e, i) => (
                <li key={i} className="flex gap-2.5 rounded px-2 py-1.5">
                  <span className="mt-0.5 grid size-4 shrink-0 place-items-center rounded-full border border-line text-[10px] text-fg-3">{i + 1}</span>
                  <div className="min-w-0">
                    <p className="text-[12px] text-fg">{e.label}</p>
                    {e.location && <p className="mono text-[11px] text-fg-3 truncate">{e.location.file}{e.location.line ? `:${e.location.line}` : ''}{e.location.context ? ` · ${e.location.context}` : ''}</p>}
                    {e.detail && <p className="text-[12px] text-fg-2">{e.detail}</p>}
                  </div>
                </li>
              ))}
            </ol>
          </Panel>
          <Panel title="Locations" bodyClass="py-1">
            {f.locations.map((l, i) => (
              <div key={i} className="px-4 py-1 mono text-[11px] text-fg-2 truncate">{l.file}{l.line ? `:${l.line}` : ''}</div>
            ))}
          </Panel>
        </aside>
      </div>
      {f.fix && <FixDialog open={fixOpen} onClose={() => setFixOpen(false)} f={f} pid={project.id} />}
      <IgnoreDialog open={ignoreOpen} onClose={() => setIgnoreOpen(false)} f={f} pid={project.id} onDone={bump} />
    </div>
  )
}
