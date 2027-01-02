import { FolderOpen, Play, Plus, Settings2, Trash2, Upload } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { PageHeader } from '../components/AppShell'
import { Badge, Button, Dialog, Empty, ErrorNote, Field, inputCls, Loading, Segmented, Toggle } from '../components/ui'
import { api, ApiError, type Project } from '../lib/api'
import { ago, bytes, cx, fileRoleLabel, plural } from '../lib/format'
import { useApp } from '../lib/state'

/** Mirrors backend discovery.classify so only supported files ever leave the browser. */
export function isSupportedConfig(rel: string): boolean {
  const parts = rel.split('/')
  const name = parts[parts.length - 1].toLowerCase()
  if (parts.some((p) => ['node_modules', '.git', 'vendor', '.venv', 'dist', 'build'].includes(p))) return false
  if (name === '.env' || name.startsWith('.env.') || name.endsWith('.env')) return true
  if (/^(docker-)?compose(\.[\w.-]+)?\.ya?ml$/.test(name)) return true
  if (name === 'dockerfile' || name.startsWith('dockerfile.') || name.endsWith('.dockerfile')) return true
  if (parts.length >= 3 && parts[parts.length - 3] === '.github' && parts[parts.length - 2] === 'workflows' && /\.ya?ml$/.test(name)) return true
  if (name === '.gitlab-ci.yml' || (/\.ya?ml$/.test(name) && name.includes('gitlab-ci'))) return true
  return false
}

type Discovery = Awaited<ReturnType<typeof api.discover>>

export function NewProjectDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { reloadProjects, selectProject, startScan, toast } = useApp()
  const nav = useNavigate()
  const [step, setStep] = useState<'form' | 'discover'>('form')
  const [name, setName] = useState('')
  const [source, setSource] = useState<'local' | 'upload'>('local')
  const [path, setPath] = useState('')
  const [includeSource, setIncludeSource] = useState(false)
  const [globs, setGlobs] = useState('')
  const [files, setFiles] = useState<{ file: File; rel: string }[]>([])
  const [skippedCount, setSkippedCount] = useState(0)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [created, setCreated] = useState<Project | null>(null)
  const [disc, setDisc] = useState<Discovery | null>(null)
  const dirInput = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (!open) return
    setStep('form'); setName(''); setPath(''); setFiles([]); setErr(null); setCreated(null); setDisc(null); setIncludeSource(false); setGlobs(''); setSkippedCount(0)
  }, [open])
  useEffect(() => { dirInput.current?.setAttribute('webkitdirectory', '') }, [open, source])

  const pick = (list: FileList | null) => {
    if (!list) return
    const all = Array.from(list).map((f) => ({ file: f, rel: (f.webkitRelativePath || f.name).split('/').slice(1).join('/') || f.name }))
    const ok = all.filter((x) => isSupportedConfig(x.rel))
    setFiles(ok)
    setSkippedCount(all.length - ok.length)
    if (!name && list[0]?.webkitRelativePath) setName(list[0].webkitRelativePath.split('/')[0])
  }

  const create = async () => {
    setErr(null); setBusy(true)
    let pending: Project | null = null
    try {
      const exclude = globs.split(',').map((s) => s.trim()).filter(Boolean)
      const p = await api.createProject({ name: name.trim(), source_type: source, path: source === 'local' ? path.trim() : undefined, include_source: includeSource, exclude_globs: exclude })
      pending = p
      if (source === 'upload') {
        const fd = new FormData()
        files.forEach((f) => { fd.append('files', f.file, f.file.name); fd.append('paths', f.rel) })
        const r = await api.upload(p.id, fd)
        if (r.rejected.length) toast({ tone: 'info', title: `${plural(r.rejected.length, 'file')} rejected`, body: r.rejected.slice(0, 3).map((x) => `${x.path}: ${x.reason}`).join(' · ') })
      }
      pending = null
      setCreated(p)
      setDisc(await api.discover(p.id))
      setStep('discover')
      await reloadProjects()
      selectProject(p.id)
    } catch (e) {
      // The project exists before its files arrive. Do not leave an empty one behind when the upload fails.
      if (pending) await api.deleteProject(pending.id).catch(() => undefined)
      setErr(e instanceof ApiError ? e.message : 'Could not create project')
    } finally { setBusy(false) }
  }

  const scanNow = async () => {
    if (!created) return
    onClose()
    await startScan(created.id)
    nav('/app')
  }

  const valid = name.trim() && (source === 'local' ? path.trim() : files.length > 0)
  return (
    <Dialog open={open} onClose={onClose} title={step === 'form' ? 'New project' : 'Discovered configuration'} width={600}
      footer={step === 'form'
        ? <><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" disabled={!valid || busy} onClick={create}>{busy ? 'Creating…' : 'Create & discover'}</Button></>
        : <><Button variant="ghost" onClick={onClose}>Later</Button><Button variant="primary" icon={<Play size={13} />} disabled={!disc?.files.length} onClick={scanNow}>Run scan</Button></>}>
      {err && <div className="mb-3"><ErrorNote message={err} /></div>}
      {step === 'form' ? (
        <div className="space-y-4">
          <Field label="Project name" htmlFor="np-name"><input id="np-name" className={inputCls} value={name} maxLength={80} onChange={(e) => setName(e.target.value)} placeholder="orders-api" /></Field>
          <div className="space-y-1.5">
            <p className="text-[12px] font-medium">Source</p>
            <Segmented label="Source" value={source} onChange={setSource} options={[{ id: 'local', label: <><FolderOpen size={13} />Local folder</> }, { id: 'upload', label: <><Upload size={13} />Upload folder</> }]} />
          </div>
          {source === 'local' ? (
            <Field label="Folder path" htmlFor="np-path" hint="An absolute path on this machine. Keyweft only reads inside it, never follows symlinks out of it, and refuses system directories.">
              <input id="np-path" className={cx(inputCls, 'mono')} value={path} onChange={(e) => setPath(e.target.value)} placeholder="/home/you/code/orders-api" />
            </Field>
          ) : (
            <div className="space-y-1.5">
              <p className="text-[12px] font-medium">Folder</p>
              <label className="flex cursor-pointer flex-col items-center justify-center gap-1 rounded-md border border-dashed border-line-strong px-4 py-6 text-center hover:bg-surface-2">
                <Upload size={16} className="text-fg-3" />
                <span>{files.length ? `${plural(files.length, 'configuration file')} selected` : 'Choose a project folder'}</span>
                <span className="text-[12px] text-fg-3">Only supported config files are uploaded{skippedCount ? `. ${plural(skippedCount, 'other file')} ${skippedCount === 1 ? 'stays' : 'stay'} on your machine.` : '.'}</span>
                <input ref={dirInput} type="file" multiple className="sr-only" onChange={(e) => pick(e.target.files)} />
              </label>
              {files.length > 0 && <ul className="max-h-28 overflow-auto rounded-md border border-line p-2 mono text-[11px] text-fg-2">{files.map((f) => <li key={f.rel}>{f.rel}</li>)}</ul>}
            </div>
          )}
          <div className="flex items-start justify-between gap-4 rounded-md border border-line p-3">
            <div>
              <p className="font-medium">Scan application source for env reads</p>
              <p className="text-[12px] text-fg-3">Reads code files (.py, .ts, .go…) for <span className="mono">process.env.X</span>-style lookups so unused variables can be confirmed. Off by default because it reads beyond configuration.</p>
            </div>
            <Toggle checked={includeSource} onChange={setIncludeSource} label="Scan application source" />
          </div>
          <Field label="Exclude paths" hint="Comma-separated globs, e.g. examples/*, legacy/**" htmlFor="np-globs">
            <input id="np-globs" className={cx(inputCls, 'mono')} value={globs} onChange={(e) => setGlobs(e.target.value)} placeholder="examples/*" />
          </Field>
        </div>
      ) : (
        <div className="space-y-3">
          <p className="text-fg-2">Keyweft found these files. Nothing has been parsed yet. Review, then run the scan.</p>
          {disc && disc.files.length === 0 && <ErrorNote message="No supported configuration files were found in this location." />}
          <div tabIndex={0} role="region" aria-label="Discovered files" className="max-h-72 overflow-auto rounded-md border border-line">
            <table className="table">
              <tbody>
                {disc?.files.map((f) => (
                  <tr key={f.path}><td className="mono text-[12px]">{f.path}</td><td className="text-fg-2">{fileRoleLabel(f.kind, f.role)}</td><td className="text-right text-fg-3 text-[12px]">{bytes(f.size)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
          {disc && disc.skipped.length > 0 && <p className="text-[12px] text-fg-3">{disc.skipped.length} skipped: {disc.skipped.slice(0, 3).map((s) => `${s.path} (${s.reason})`).join(', ')}</p>}
        </div>
      )}
    </Dialog>
  )
}

function ScopeDialog({ p, onClose }: { p: Project | null; onClose: () => void }) {
  const { reloadProjects, toast } = useApp()
  const [name, setName] = useState('')
  const [inc, setInc] = useState(false)
  const [globs, setGlobs] = useState('')
  useEffect(() => { if (p) { setName(p.name); setInc(p.include_source); setGlobs(p.exclude_globs.join(', ')) } }, [p])
  if (!p) return null
  const save = async () => {
    try {
      await api.patchProject(p.id, { name: name.trim(), include_source: inc, exclude_globs: globs.split(',').map((s) => s.trim()).filter(Boolean) })
      await reloadProjects(); toast({ tone: 'ok', title: 'Scan scope saved', body: 'Applies to the next scan.' }); onClose()
    } catch (e) { toast({ tone: 'error', title: 'Could not save', body: e instanceof Error ? e.message : undefined }) }
  }
  return (
    <Dialog open onClose={onClose} title="Project settings" footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" onClick={save}>Save</Button></>}>
      <div className="space-y-4">
        <Field label="Name" htmlFor="ps-name"><input id="ps-name" className={inputCls} value={name} onChange={(e) => setName(e.target.value)} maxLength={80} /></Field>
        <div className="flex items-center justify-between gap-4"><span>Scan application source for env reads</span><Toggle checked={inc} onChange={setInc} label="Scan application source" /></div>
        <Field label="Exclude paths" hint="Comma-separated globs" htmlFor="ps-globs"><input id="ps-globs" className={cx(inputCls, 'mono')} value={globs} onChange={(e) => setGlobs(e.target.value)} /></Field>
      </div>
    </Dialog>
  )
}

export function Projects() {
  const { projects, projectId, selectProject, startScan, activeScan, reloadProjects, toast } = useApp()
  const [params, setParams] = useSearchParams()
  const nav = useNavigate()
  const [scope, setScope] = useState<Project | null>(null)
  const [del, setDel] = useState<Project | null>(null)
  const [delText, setDelText] = useState('')
  const newOpen = params.get('new') === '1'
  const closeNew = () => setParams({}, { replace: true })

  const doDelete = async () => {
    if (!del) return
    try { await api.deleteProject(del.id); toast({ tone: 'ok', title: 'Project deleted', body: 'Scans, findings, uploads and backups were removed.' }); setDel(null); await reloadProjects() }
    catch (e) { toast({ tone: 'error', title: 'Delete failed', body: e instanceof Error ? e.message : undefined }) }
  }
  const demo = async () => { const p = await api.createDemo(); await reloadProjects(); selectProject(p.id); await startScan(p.id); nav('/app') }

  return (
    <div>
      <PageHeader title="Projects" description="Each project is a folder Keyweft is allowed to read."
        actions={<>{!projects?.some((p) => p.is_demo) && <Button onClick={demo}>Add demo workspace</Button>}<Button variant="primary" icon={<Plus size={13} />} onClick={() => setParams({ new: '1' })}>New project</Button></>} />
      {!projects ? <Loading /> : projects.length === 0 ? (
        <Empty title="No projects" body="Create a project from a local folder or an uploaded folder, or explore the demo workspace."
          action={<div className="flex gap-2"><Button variant="primary" onClick={() => setParams({ new: '1' })}>New project</Button><Button onClick={demo}>Open demo workspace</Button></div>} />
      ) : (
        <div className="overflow-x-auto">
          <table className="table">
            <thead><tr><th>Project</th><th className="hidden xl:table-cell">Location</th><th>Last scan</th><th className="text-right">Open</th><th className="hidden lg:table-cell">Scope</th><th /></tr></thead>
            <tbody>
              {projects.map((p) => {
                const running = activeScan?.status === 'running' && activeScan.project_id === p.id
                const s = p.last_scan?.summary
                return (
                  <tr key={p.id} className={cx('row-link', p.id === projectId && 'bg-surface-2/50')} onClick={() => { selectProject(p.id); nav('/app') }}>
                    <td className="py-2">
                      <div className="flex items-center gap-2"><button className="font-medium whitespace-nowrap hover:underline underline-offset-2">{p.name}</button>{p.is_demo && <Badge tone="warn">Demo</Badge>}{p.id === projectId && <Badge tone="accent">Current</Badge>}</div>
                      <div className="text-[12px] text-fg-3">{p.source_type === 'local' ? 'Local folder' : p.source_type === 'upload' ? 'Uploaded files' : 'Sample repository'}</div>
                    </td>
                    <td className="hidden xl:table-cell mono text-[12px] text-fg-2 max-w-[320px] truncate" title={p.display_path}>{p.display_path}</td>
                    <td className="whitespace-nowrap text-[12px]">{running ? <span className="text-accent">Scanning…</span> : p.last_scan ? <span className="text-fg-2">{ago(p.last_scan.finished_at)} · {s?.files} files · health {s?.health}</span> : <span className="text-fg-3">Never</span>}</td>
                    <td className="text-right tabular-nums">{p.finding_counts?.open ?? 0}</td>
                    <td className="hidden lg:table-cell whitespace-nowrap text-[12px] text-fg-3">{p.include_source ? 'config + source' : 'config only'}{p.exclude_globs.length ? ` · ${p.exclude_globs.length} excludes` : ''}</td>
                    <td className="text-right whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                      <Button size="sm" variant="ghost" disabled={running} onClick={() => { selectProject(p.id); startScan(p.id) }} icon={<Play size={12} />}>Scan</Button>
                      <Button size="sm" variant="ghost" onClick={() => setScope(p)} aria-label={`Settings for ${p.name}`} icon={<Settings2 size={12} />} />
                      <Button size="sm" variant="ghost" onClick={() => { setDel(p); setDelText('') }} aria-label={`Delete ${p.name}`} icon={<Trash2 size={12} />} />
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      <NewProjectDialog open={newOpen} onClose={closeNew} />
      <ScopeDialog p={scope} onClose={() => setScope(null)} />
      <Dialog open={!!del} onClose={() => setDel(null)} title="Delete project"
        footer={<><Button variant="ghost" onClick={() => setDel(null)}>Cancel</Button><Button variant="danger" disabled={delText !== del?.name} onClick={doDelete}>Delete permanently</Button></>}>
        <p>This permanently deletes <b>{del?.name}</b>: its scan history, findings, exclusions, uploaded files and remediation backups. {del?.source_type === 'local' && 'Your project folder itself is not touched.'}</p>
        <Field label={`Type “${del?.name}” to confirm`} htmlFor="del-confirm"><input id="del-confirm" className={inputCls} value={delText} onChange={(e) => setDelText(e.target.value)} /></Field>
      </Dialog>
    </div>
  )
}
