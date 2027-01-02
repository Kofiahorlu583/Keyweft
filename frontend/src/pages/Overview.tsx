import { ArrowRight, Info } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { PageHeader } from '../components/AppShell'
import { HealthLine, SeverityBars } from '../components/Charts'
import { Badge, Button, Empty, ErrorNote, Loading, Panel, SevBadge, sevVar } from '../components/ui'
import { api } from '../lib/api'
import { ACTION_LABELS, ago, duration, fileRoleLabel, plural } from '../lib/format'
import { useApp, useData } from '../lib/state'

export function NoProject() {
  const nav = useNavigate()
  const { reloadProjects, selectProject, startScan } = useApp()
  return (
    <Empty title="No projects yet" body="Point Keyweft at a project folder, upload configuration files, or explore the demo workspace."
      action={<div className="flex gap-2">
        <Button variant="primary" onClick={() => nav('/app/projects?new=1')}>New project</Button>
        <Button onClick={async () => { const p = await api.createDemo(); await reloadProjects(); selectProject(p.id); await startScan(p.id) }}>Open demo workspace</Button>
      </div>} />
  )
}

function Stat({ label, value, sub, help, tone }: { label: string; value: React.ReactNode; sub?: React.ReactNode; help?: string; tone?: string }) {
  return (
    <div className="px-4 py-3 min-w-0">
      <p className="label flex items-center gap-1">{label}{help && <span title={help} className="cursor-help"><Info size={11} /></span>}</p>
      <p className="mt-1 text-[22px] font-semibold tracking-tight tabular-nums" style={tone ? { color: tone } : undefined}>{value}</p>
      {sub && <p className="text-[12px] text-fg-3 truncate">{sub}</p>}
    </div>
  )
}

export const HEALTH_HELP = 'Health = 100 − min(100, 15×critical + 6×high + 2×medium + 0.5×low) over open findings. Informational findings carry no weight.'

export function Overview() {
  const { project, projects, startScan, activeScan } = useApp()
  const nav = useNavigate()
  const { data, error, loading, reload } = useData(() => project ? api.overview(project.id) : null, [project?.id])
  if (!projects) return <Loading />
  if (!project) return <NoProject />
  if (error) return <div className="p-6"><ErrorNote message={error} onRetry={reload} /></div>
  if (loading && !data) return <Loading label="Loading overview" />
  if (!data) return null
  const s = data.last_scan?.summary
  const running = activeScan?.status === 'running' && activeScan.project_id === project.id

  return (
    <div>
      <PageHeader
        title={<span className="flex items-center gap-2">{project.name}{project.is_demo && <Badge tone="warn">Demo data</Badge>}</span>}
        description={<span className="mono text-[12px]">{project.display_path}</span>}
        actions={<>
          <Button onClick={() => nav('/app/map')}>Open map</Button>
          <Button variant="primary" onClick={() => nav('/app/findings')}>Review findings</Button>
        </>}
      />
      {!data.last_scan ? (
        <Empty title="This project has not been scanned" body="A scan discovers configuration files, extracts variables, and compares them with each other. Nothing is modified."
          action={<Button variant="primary" disabled={running} onClick={() => startScan()}>{running ? 'Scanning…' : 'Run first scan'}</Button>} />
      ) : (
        <div className="space-y-4 p-4 md:p-6">
          <section className="panel grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 divide-x divide-y xl:divide-y-0 divide-line">
            <Stat label="Health" value={data.health ?? '—'} help={HEALTH_HELP}
              tone={data.health == null ? undefined : data.health >= 85 ? 'var(--accent)' : data.health >= 60 ? 'var(--medium)' : 'var(--high)'}
              sub={`consistency ${s?.consistency ?? 0}% of variables`} />
            <Stat label="Config files" value={s?.files ?? 0} sub={s?.source_files ? `+ ${s.source_files} source ${s.source_files === 1 ? 'file' : 'files'}` : 'env · compose · docker · ci'} />
            <Stat label="Variables" value={s?.variables ?? 0} sub={`${s?.baseline.join(', ') || 'no template'} baseline`} />
            <Stat label="Open findings" value={data.finding_counts.open} sub={`${data.finding_counts.resolved} resolved · ${data.finding_counts.ignored} ignored`} />
            <Stat label="Critical + high" value={data.open_by_severity.critical + data.open_by_severity.high}
              tone={data.open_by_severity.critical + data.open_by_severity.high ? 'var(--high)' : undefined} sub="likely to break a deploy" />
            <Stat label="Last scan" value={<span className="text-[16px]">{ago(data.last_scan.finished_at)}</span>} sub={`${duration(data.last_scan.duration_ms)} · ${s?.parse_errors ? `${s.parse_errors} parse errors` : 'no parse errors'}`} />
          </section>

          <div className="grid gap-4 xl:grid-cols-3">
            <div className="space-y-4 xl:col-span-2 min-w-0">
              <Panel title="Health across scans" actions={<span className="text-[12px] text-fg-3">{data.trend.length} completed {data.trend.length === 1 ? 'scan' : 'scans'}</span>} bodyClass="px-3 pb-2 pt-3">
                {data.trend.length < 2 && <p className="px-1 pb-1 text-[12px] text-fg-3">The trend appears after the next scan.</p>}
                <HealthLine points={data.trend.map((t) => ({ at: t.at, health: t.health, findings: t.findings }))} />
              </Panel>

              <Panel title="Latest findings" actions={<Link to="/app/findings" className="inline-flex items-center gap-1 text-[12px] text-fg-2 hover:text-fg">All findings <ArrowRight size={12} /></Link>}>
                {data.latest_findings.length === 0 ? <Empty compact title="No open findings" body="Every scanned variable is consistent across files." /> : (
                  <div className="overflow-x-auto">
                    <table className="table">
                      <tbody>
                        {data.latest_findings.map((f) => (
                          <tr key={f.id} className="row-link sev-rule" style={{ ['--sev' as string]: sevVar(f.severity) }} onClick={() => nav(`/app/findings/${f.id}`)}>
                            <td className="w-[92px]"><SevBadge s={f.severity} /></td>
                            <td className="min-w-[280px]"><Link to={`/app/findings/${f.id}`} className="hover:underline underline-offset-2" onClick={(e) => e.stopPropagation()}>{f.title}</Link></td>
                            <td className="text-fg-3 text-[12px] whitespace-nowrap text-right">{ago(f.first_seen)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Panel>

              <Panel title="Discovered files" actions={<span className="text-[12px] text-fg-3">from scan {data.last_scan.id.slice(4, 10)}</span>}>
                <div className="overflow-x-auto">
                  <table className="table">
                    <thead><tr><th>File</th><th>Type</th><th className="text-right">Variables</th><th className="text-right">Open findings</th><th>Parse</th></tr></thead>
                    <tbody>
                      {data.files.map((f) => {
                        const open = data.most_affected.find((m) => m.path === f.path)?.open ?? 0
                        return (
                          <tr key={f.path} className="row-link" onClick={() => nav(`/app/findings?file=${encodeURIComponent(f.path)}`)}>
                            <td className="mono text-[12px]"><Link to={`/app/findings?file=${encodeURIComponent(f.path)}`} onClick={(e) => e.stopPropagation()} className="hover:underline underline-offset-2">{f.path}</Link></td>
                            <td className="text-fg-2">{fileRoleLabel(f.kind, f.role)}</td>
                            <td className="text-right tabular-nums">{f.variables}</td>
                            <td className="text-right tabular-nums">{open || <span className="text-fg-3">0</span>}</td>
                            <td>{f.issues.some((i) => i.fatal) ? <Badge tone="danger">error</Badge> : f.issues.length ? <Badge tone="warn">{f.issues.length} warnings</Badge> : <span className="text-fg-3 text-[12px]">ok</span>}</td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              </Panel>
            </div>

            <div className="space-y-4 min-w-0">
              <Panel title="Open findings by severity" bodyClass="p-3">
                <SeverityBars counts={data.open_by_severity} onPick={(sv) => nav(`/app/findings?severity=${sv}`)} />
              </Panel>
              <Panel title="Most affected files" bodyClass="py-1">
                {data.most_affected.length === 0 ? <p className="px-4 py-3 text-fg-3">No affected files.</p> : data.most_affected.map((m) => (
                  <button key={m.path} onClick={() => nav(`/app/findings?file=${encodeURIComponent(m.path)}`)} className="flex w-full items-center justify-between gap-3 px-4 h-8 hover:bg-surface-2 text-left">
                    <span className="mono text-[12px] truncate">{m.path}</span>
                    <span className="tabular-nums text-fg-2 text-[12px]">{m.open}</span>
                  </button>
                ))}
              </Panel>
              <Panel title="Recent scans" actions={<Link to="/app/scans" className="text-[12px] text-fg-2 hover:text-fg">History</Link>} bodyClass="py-1">
                {data.recent_scans.map((sc) => (
                  <Link key={sc.id} to={`/app/scans?scan=${sc.id}`} className="flex items-center gap-3 px-4 h-8 hover:bg-surface-2">
                    <span className="size-1.5 rounded-full" style={{ background: sc.status === 'completed' ? 'var(--accent)' : sc.status === 'failed' ? 'var(--critical)' : 'var(--text-3)' }} />
                    <span className="flex-1 truncate text-[12px]">{sc.status === 'completed' ? plural(sc.summary?.findings ?? 0, 'finding') : sc.status}<span className="text-fg-3"> · {sc.trigger}</span></span>
                    <span className="text-[11px] text-fg-3">{ago(sc.started_at)}</span>
                  </Link>
                ))}
              </Panel>
              <Panel title="Activity" bodyClass="py-1">
                {data.activity.slice(0, 8).map((a) => (
                  <div key={a.id} className="px-4 py-1.5">
                    <div className="flex justify-between gap-2 text-[12px]"><span>{ACTION_LABELS[a.action] ?? a.action}</span><span className="text-fg-3 text-[11px]">{ago(a.ts)}</span></div>
                    <p className="text-[12px] text-fg-3 truncate">{a.detail}</p>
                  </div>
                ))}
              </Panel>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
