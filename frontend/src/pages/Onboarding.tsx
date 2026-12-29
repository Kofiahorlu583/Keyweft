import { ArrowRight, Check, FolderOpen, Sparkles } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Mark, Weave } from '../components/Logo'
import { Button, ErrorNote, SevBadge, Toasts } from '../components/ui'
import { api, type Finding, type Graph, type Project } from '../lib/api'
import { cx, fileRoleLabel } from '../lib/format'
import { useApp } from '../lib/state'
import { NewProjectDialog } from './Projects'

const STEPS = ['Welcome', 'Create a project', 'Choose files', 'Discover configuration', 'Run the first scan', 'See relationships', 'Investigate a finding']

export function Onboarding() {
  const { reloadProjects, selectProject, startScan, activeScan, version } = useApp()
  const nav = useNavigate()
  const [step, setStep] = useState(0)
  const [project, setProject] = useState<Project | null>(null)
  const [disc, setDisc] = useState<Awaited<ReturnType<typeof api.discover>> | null>(null)
  const [graph, setGraph] = useState<Graph | null>(null)
  const [top, setTop] = useState<Finding | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [ownOpen, setOwnOpen] = useState(false)
  const finish = () => localStorage.setItem('keyweft.onboarded', '1')

  const useDemo = async () => {
    setErr(null)
    try {
      const p = await api.createDemo()
      setProject(p)
      await reloadProjects()
      selectProject(p.id)
      setStep(2)
    } catch (e) { setErr(e instanceof Error ? e.message : 'Could not create demo') }
  }
  useEffect(() => {
    if (step === 3 && project && !disc) api.discover(project.id).then(setDisc).catch((e) => setErr(e.message))
  }, [step, project, disc])
  const scanning = activeScan?.status === 'running' && activeScan.project_id === project?.id
  useEffect(() => {
    if (step !== 4 || !project || scanning) return
    api.overview(project.id).then(async (o) => {
      if (o.last_scan) {
        const [g, fs] = await Promise.all([api.graph(project.id), api.findings(project.id, { status: 'open', sort: 'severity' })])
        setGraph(g); setTop(fs[0] ?? null); setStep(5)
      }
    }).catch(() => undefined)
  }, [step, project, scanning, version])

  const driftEdges = graph?.edges.filter((e) => e.drift.length) ?? []

  return (
    <div className="grid-bg min-h-full" style={{ ['--mark-bg' as string]: 'var(--bg)' }}>
      <div className="mx-auto flex max-w-5xl flex-col gap-8 px-5 py-8 md:flex-row md:py-14">
        <aside className="md:w-56 shrink-0">
          <Link to="/" className="inline-flex items-center gap-2"><Mark size={20} /><span className="font-semibold text-[14px]">Keyweft</span></Link>
          <ol className="mt-8 hidden space-y-1 md:block" aria-label="Onboarding steps">
            {STEPS.map((s, i) => (
              <li key={s} className={cx('flex items-center gap-2.5 h-8 text-[13px]', i === step ? 'text-fg' : i < step ? 'text-fg-2' : 'text-fg-3')} aria-current={i === step ? 'step' : undefined}>
                <span className={cx('grid size-5 place-items-center rounded-full border text-[10px]', i < step ? 'border-accent bg-accent text-accent-ink' : i === step ? 'border-fg-2' : 'border-line')}>
                  {i < step ? <Check size={11} /> : i + 1}
                </span>{s}
              </li>
            ))}
          </ol>
          <p className="mt-2 text-[12px] text-fg-3 md:hidden">Step {step + 1} of {STEPS.length}: {STEPS[step]}</p>
        </aside>

        <section className="panel flex-1 p-6 md:p-8 min-h-[420px]">
          {err && <div className="mb-4"><ErrorNote message={err} /></div>}
          {step === 0 && (
            <div className="max-w-lg">
              <h1 className="text-[24px] font-semibold tracking-tight">Welcome to Keyweft</h1>
              <p className="mt-3 text-[14px] text-fg-2 leading-relaxed">Your <span className="mono text-fg">.env.example</span>, Compose files, Dockerfiles and CI workflows all describe the same variables. Keyweft reads them together and shows where they disagree, before a deploy finds out.</p>
              <ul className="mt-5 space-y-2 text-fg-2">
                <li className="flex gap-2"><Check size={14} className="mt-0.5 text-accent" />Static analysis only. Nothing is executed.</li>
                <li className="flex gap-2"><Check size={14} className="mt-0.5 text-accent" />Runs on this machine. Values are never stored.</li>
                <li className="flex gap-2"><Check size={14} className="mt-0.5 text-accent" />Files change only when you approve a diff.</li>
              </ul>
              <div className="mt-8 flex gap-2"><Button variant="primary" onClick={() => setStep(1)}>Get started <ArrowRight size={13} /></Button>
                <Button variant="ghost" onClick={() => { finish(); nav('/app') }}>Skip</Button></div>
            </div>
          )}
          {step === 1 && (
            <div>
              <h2 className="text-[18px] font-semibold">Create your first project</h2>
              <p className="mt-1 text-fg-2">Start with the demo workspace to see a realistic drifted repository, or point Keyweft at your own.</p>
              <div className="mt-6 grid gap-3 sm:grid-cols-2">
                <button onClick={useDemo} className="rounded-lg border border-line p-4 text-left hover:border-line-strong hover:bg-surface-2">
                  <Sparkles size={16} className="text-accent" />
                  <p className="mt-3 font-medium">Demo workspace</p>
                  <p className="mt-1 text-[12px] text-fg-2">“Acme Orders API”: a sample repo with a template, Compose, Dockerfile and a GitHub workflow that have drifted apart. Clearly labelled as demo data.</p>
                </button>
                <button onClick={() => setOwnOpen(true)} className="rounded-lg border border-line p-4 text-left hover:border-line-strong hover:bg-surface-2">
                  <FolderOpen size={16} className="text-fg-2" />
                  <p className="mt-3 font-medium">Your project</p>
                  <p className="mt-1 text-[12px] text-fg-2">A local folder path, or a folder upload. Only supported configuration files are uploaded.</p>
                </button>
              </div>
            </div>
          )}
          {step === 2 && project && (
            <div>
              <h2 className="text-[18px] font-semibold">Files to analyse</h2>
              <p className="mt-1 text-fg-2">The demo workspace is a private copy of the sample repository, so approved fixes change the copy and nothing else. Application source scanning is on for the demo, so unused variables can be confirmed.</p>
              <div className="mt-5 rounded-md border border-line bg-surface-2 p-3 mono text-[12px] text-fg-2">{project.display_path}</div>
              <Button className="mt-6" variant="primary" onClick={() => setStep(3)}>Discover files <ArrowRight size={13} /></Button>
            </div>
          )}
          {step === 3 && (
            <div>
              <h2 className="text-[18px] font-semibold">Discovered configuration</h2>
              <p className="mt-1 text-fg-2">These files will be parsed. Nothing has been read beyond names and sizes yet.</p>
              {!disc ? <div className="py-10"><Weave /></div> : (
                <ul className="mt-4 divide-y divide-line rounded-md border border-line">
                  {disc.files.map((f) => (
                    <li key={f.path} className="flex items-center justify-between px-3 h-9"><span className="mono text-[12px]">{f.path}</span><span className="text-[12px] text-fg-3">{fileRoleLabel(f.kind, f.role)}</span></li>
                  ))}
                </ul>
              )}
              <Button className="mt-6" variant="primary" disabled={!disc} onClick={async () => { setStep(4); await startScan(project!.id) }}>Run first scan <ArrowRight size={13} /></Button>
            </div>
          )}
          {step === 4 && (
            <div className="flex flex-col items-center justify-center py-12 text-center">
              <Weave size={40} label="Scanning" />
              <p className="mt-4 font-medium">{activeScan?.message ?? 'Starting scan…'}</p>
              <div className="bar mt-3 w-64"><span style={{ width: `${Math.round((activeScan?.progress ?? 0) * 100)}%` }} /></div>
              <p className="mt-3 text-[12px] text-fg-3">Parsing → mapping relationships → running detection rules</p>
            </div>
          )}
          {step === 5 && graph && (
            <div>
              <h2 className="text-[18px] font-semibold">How your files connect</h2>
              <p className="mt-1 text-fg-2">{graph.nodes.filter((n) => n.kind !== 'source').length} configuration files{graph.nodes.some((n) => n.kind === 'source') ? ' and your application code' : ''} share {graph.variables.length} variables. {driftEdges.length} of {graph.edges.length} relationships carry drift.</p>
              <ul className="mt-4 space-y-1.5">
                {driftEdges.slice(0, 5).map((e) => (
                  <li key={e.id} className="flex items-center gap-3 rounded-md border border-line px-3 h-9">
                    <span className="mono text-[12px]">{e.source.split('/').pop()}</span>
                    <span className="h-px flex-1 border-t border-dashed" style={{ borderColor: 'var(--high)' }} />
                    <span className="mono text-[12px]">{e.target.split('/').pop()}</span>
                    <span className="text-[12px] text-fg-3 w-16 text-right">{e.drift.length} {e.drift.length === 1 ? 'issue' : 'issues'}</span>
                  </li>
                ))}
              </ul>
              <div className="mt-6 flex gap-2"><Button variant="primary" onClick={() => setStep(6)}>Next <ArrowRight size={13} /></Button><Button variant="ghost" onClick={() => { finish(); nav('/app/map') }}>Open the full map</Button></div>
            </div>
          )}
          {step === 6 && (
            <div>
              <h2 className="text-[18px] font-semibold">Investigate your first finding</h2>
              {top ? (
                <div className="mt-4 rounded-lg border border-line p-4">
                  <SevBadge s={top.severity} />
                  <p className="mt-2 font-medium text-[14px]">{top.title}</p>
                  <p className="mt-1 text-fg-2">{top.explanation}</p>
                  <Button className="mt-4" variant="primary" onClick={() => { finish(); nav(`/app/findings/${top.id}`) }}>Investigate <ArrowRight size={13} /></Button>
                </div>
              ) : <p className="mt-2 text-fg-2">No open findings. Your configuration is consistent.</p>}
              <Button className="mt-4" variant="ghost" onClick={() => { finish(); nav('/app') }}>Go to the dashboard</Button>
            </div>
          )}
        </section>
      </div>
      <NewProjectDialog open={ownOpen} onClose={() => { setOwnOpen(false); finish() }} />
      <Toasts />
    </div>
  )
}
