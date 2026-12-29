import { Maximize2, Minus, Plus } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState, type PointerEvent as RPointerEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { PageHeader } from '../components/AppShell'
import { Badge, Button, Empty, ErrorNote, Loading, Segmented, SevDot, sevVar, Toggle } from '../components/ui'
import { api, type Graph, type GraphEdge, type GraphNode, type Severity } from '../lib/api'
import { cx, fileRoleLabel } from '../lib/format'
import { useApp, useData } from '../lib/state'
import { NoProject } from './Overview'

const LAYERS: { id: GraphNode['layer']; label: string }[] = [
  { id: 'env', label: 'Environment' }, { id: 'runtime', label: 'Runtime' }, { id: 'build', label: 'Build' },
  { id: 'ci', label: 'CI/CD' }, { id: 'code', label: 'Application' },
]
const NW = 228, NH = 66, COLW = 300, ROWH = 104, PAD = 48

function worst(d: GraphEdge['drift']): Severity | null {
  const order: Severity[] = ['critical', 'high', 'medium', 'low', 'info']
  for (const s of order) if (d.some((x) => x.severity === s)) return s
  return null
}

type Layout = { pos: Map<string, { x: number; y: number }>; w: number; h: number; cols: typeof LAYERS; vertical: boolean; labels: { id: string; label: string; x: number; y: number }[] }
const ROWGAP = 150, NODEGAP = 256

// Layers run left-to-right on wide canvases and top-to-bottom on narrow ones;
// the caller picks whichever fits the visible area at the larger scale.
function buildLayout(g: Graph | null, layers: Set<string>, vertical: boolean): Layout {
  const empty: Layout = { pos: new Map(), w: 0, h: 0, cols: [], vertical, labels: [] }
  if (!g) return empty
  const cols = LAYERS.filter((l) => layers.has(l.id) && g.nodes.some((n) => n.layer === l.id))
  const pos = new Map<string, { x: number; y: number }>()
  const labels: Layout['labels'] = []
  let maxPer = 1
  cols.forEach((c) => { maxPer = Math.max(maxPer, g.nodes.filter((n) => n.layer === c.id).length) })
  if (!vertical) {
    const h = PAD * 2 + 24 + maxPer * ROWH
    cols.forEach((c, ci) => {
      const ns = g.nodes.filter((n) => n.layer === c.id)
      const offset = ((maxPer - ns.length) * ROWH) / 2
      labels.push({ id: c.id, label: c.label, x: PAD + ci * COLW, y: PAD - 8 })
      ns.forEach((n, ri) => pos.set(n.id, { x: PAD + ci * COLW, y: PAD + 24 + offset + ri * ROWH }))
    })
    return { pos, w: PAD * 2 + Math.max(1, cols.length - 1) * COLW + NW, h, cols, vertical, labels }
  }
  const w = PAD * 2 + (maxPer - 1) * NODEGAP + NW
  cols.forEach((c, ri) => {
    const ns = g.nodes.filter((n) => n.layer === c.id)
    const offset = ((maxPer - ns.length) * NODEGAP) / 2
    const y = PAD + 24 + ri * ROWGAP
    labels.push({ id: c.id, label: c.label, x: PAD + offset, y: y - 22 })
    ns.forEach((n, ci) => pos.set(n.id, { x: PAD + offset + ci * NODEGAP, y }))
  })
  return { pos, w, h: PAD * 2 + 24 + Math.max(0, cols.length - 1) * ROWGAP + NH, cols, vertical, labels }
}

function fitScale(l: Layout, bw: number, bh: number) {
  return l.w && l.h ? Math.min(bw / l.w, bh / l.h) : 0
}

function useLayout(g: Graph | null, layers: Set<string>, box: { w: number; h: number }) {
  return useMemo(() => {
    const hz = buildLayout(g, layers, false), vt = buildLayout(g, layers, true)
    if (!box.w || !box.h) return hz
    return fitScale(vt, box.w, box.h) > fitScale(hz, box.w, box.h) * 1.15 ? vt : hz
  }, [g, layers, box.w, box.h])
}

function edgePath(a: { x: number; y: number }, b: { x: number; y: number }, vertical: boolean) {
  if (!vertical) {
    const [l, r] = a.x <= b.x ? [a, b] : [b, a]
    const same = l.x === r.x
    const x1 = l.x + NW, y1 = l.y + NH / 2, x2 = same ? r.x + NW : r.x, y2 = r.y + NH / 2
    return same ? `M${x1},${y1} C${x1 + 60},${y1} ${x2 + 60},${y2} ${x2},${y2}` : `M${x1},${y1} C${(x1 + x2) / 2},${y1} ${(x1 + x2) / 2},${y2} ${x2},${y2}`
  }
  const [t, u] = a.y <= b.y ? [a, b] : [b, a]
  if (t.y === u.y) {
    const [l, r] = t.x <= u.x ? [t, u] : [u, t]
    const x1 = l.x + NW / 2, x2 = r.x + NW / 2, y = l.y + NH
    return `M${x1},${y} C${x1},${y + 50} ${x2},${y + 50} ${x2},${y}`
  }
  const x1 = t.x + NW / 2, y1 = t.y + NH, x2 = u.x + NW / 2, y2 = u.y
  // Skipping a layer: bow sideways so the line does not run under the node in between.
  const skip = u.y - t.y > ROWGAP + 1 && Math.abs(x1 - x2) < NW
  const bow = skip ? NW * 0.75 + ((u.y - t.y) / ROWGAP) * 18 : 0
  const my = (y1 + y2) / 2
  return skip ? `M${x1},${y1} C${x1 + bow},${y1 + 40} ${x2 + bow},${y2 - 40} ${x2},${y2}` : `M${x1},${y1} C${x1},${my} ${x2},${my} ${x2},${y2}`
}

function GraphView({ g, onOpenFinding }: { g: Graph; onOpenFinding: (id: string) => void }) {
  const [layers, setLayers] = useState(new Set(LAYERS.map((l) => l.id as string)))
  const [problemsOnly, setProblemsOnly] = useState(false)
  const [selected, setSelected] = useState<string | null>(null)
  const [view, setView] = useState({ x: 0, y: 0, k: 1 })
  const box = useRef<HTMLDivElement>(null)
  const [boxSize, setBoxSize] = useState({ w: 0, h: 0 })
  useEffect(() => {
    const el = box.current
    if (!el) return
    const ro = new ResizeObserver(() => setBoxSize({ w: el.clientWidth, h: el.clientHeight }))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  const drag = useRef<{ x: number; y: number; vx: number; vy: number; moved: boolean } | null>(null)
  const { pos, w, h, vertical, labels } = useLayout(g, layers, boxSize)
  const nodes = g.nodes.filter((n) => pos.has(n.id))
  const edges = g.edges.filter((e) => pos.has(e.source) && pos.has(e.target) && (!problemsOnly || e.drift.length > 0))

  const fit = useCallback(() => {
    const el = box.current
    if (!el || !w) return
    const k = Math.min(1.1, Math.max(0.45, Math.min(el.clientWidth / w, el.clientHeight / h)))
    setView({ k, x: (el.clientWidth - w * k) / 2, y: Math.max(0, (el.clientHeight - h * k) / 2) })
  }, [w, h])
  useEffect(() => { fit() }, [fit, boxSize.w, boxSize.h])

  const zoom = (f: number, cx?: number, cy?: number) => setView((v) => {
    const k = Math.min(2.2, Math.max(0.3, v.k * f))
    const el = box.current
    const px = cx ?? (el ? el.clientWidth / 2 : 0), py = cy ?? (el ? el.clientHeight / 2 : 0)
    return { k, x: px - ((px - v.x) * k) / v.k, y: py - ((py - v.y) * k) / v.k }
  })
  useEffect(() => {
    const el = box.current
    if (!el) return
    const onWheel = (e: WheelEvent) => {
      e.preventDefault()
      const r = el.getBoundingClientRect()
      zoom(e.deltaY < 0 ? 1.1 : 1 / 1.1, e.clientX - r.left, e.clientY - r.top)
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [])

  const onDown = (e: RPointerEvent) => {
    if ((e.target as HTMLElement).closest('[data-node]')) return
    drag.current = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y, moved: false };
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
  }
  const onMove = (e: RPointerEvent) => {
    const d = drag.current
    if (!d) return
    if (Math.abs(e.clientX - d.x) + Math.abs(e.clientY - d.y) > 3) d.moved = true
    setView((v) => ({ ...v, x: d.vx + e.clientX - d.x, y: d.vy + e.clientY - d.y }))
  }
  const onUp = () => { if (drag.current && !drag.current.moved) setSelected(null); drag.current = null }

  const sel = selected ? g.nodes.find((n) => n.id === selected) : null
  const selEdges = sel ? edges.filter((e) => e.source === sel.id || e.target === sel.id) : []
  const linked = new Set(selEdges.flatMap((e) => [e.source, e.target]))
  const onKeyNode = (e: React.KeyboardEvent, id: string) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setSelected(id === selected ? null : id) } }

  return (
    <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
      <div className="relative min-h-[420px] flex-1 overflow-hidden border-b lg:border-b-0 lg:border-r border-line">
        <div className="absolute left-3 right-14 top-3 z-10 flex flex-wrap items-center gap-1.5">
          {LAYERS.filter((l) => g.nodes.some((n) => n.layer === l.id)).map((l) => (
            <button key={l.id} aria-pressed={layers.has(l.id)} onClick={() => setLayers((s) => { const n = new Set(s); if (n.has(l.id)) n.delete(l.id); else n.add(l.id); return n })}
              className={cx('h-7 rounded-md border px-2 text-[12px] bg-surface', layers.has(l.id) ? 'border-line-strong text-fg' : 'border-line text-fg-3 line-through')}>
              {l.label}
            </button>
          ))}
          <label className="ml-1 inline-flex h-7 items-center gap-2 rounded-md border border-line bg-surface px-2 text-[12px] text-fg-2">
            <Toggle checked={problemsOnly} onChange={setProblemsOnly} label="Show only drifting relationships" />Drift only
          </label>
        </div>
        <div className="absolute right-3 top-3 z-10 flex flex-col overflow-hidden rounded-md border border-line bg-surface">
          <button className="grid size-7 place-items-center hover:bg-surface-2" onClick={() => zoom(1.2)} aria-label="Zoom in"><Plus size={13} /></button>
          <button className="grid size-7 place-items-center hover:bg-surface-2 border-y border-line" onClick={() => zoom(1 / 1.2)} aria-label="Zoom out"><Minus size={13} /></button>
          <button className="grid size-7 place-items-center hover:bg-surface-2" onClick={fit} aria-label="Fit to screen"><Maximize2 size={12} /></button>
        </div>
        <div className="absolute bottom-3 left-3 z-10 flex items-center gap-3 rounded-md border border-line bg-surface px-2.5 py-1.5 text-[11px] text-fg-2">
          <span className="flex items-center gap-1.5"><span className="h-[2px] w-4 bg-[var(--border-strong)]" />shared variables</span>
          <span className="flex items-center gap-1.5"><span className="h-[2px] w-4" style={{ background: 'var(--high)' }} />drift (colour = worst severity)</span>
        </div>
        <div ref={box} className="grid-bg absolute inset-0 cursor-grab active:cursor-grabbing touch-none" onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp}>
          <div style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.k})`, transformOrigin: '0 0', width: w, height: h, position: 'absolute' }}>
            {labels.map((c) => (
              <div key={c.id} className="label absolute" style={{ left: c.x, top: c.y }}>{c.label}</div>
            ))}
            <svg width={w} height={h} className="absolute inset-0 overflow-visible" aria-hidden>
              {edges.map((e) => {
                const d = edgePath(pos.get(e.source)!, pos.get(e.target)!, vertical)
                const sv = worst(e.drift)
                const active = !sel || e.source === sel.id || e.target === sel.id
                return (
                  <path key={e.id} d={d} fill="none" className="map-edge"
                    stroke={sv ? sevVar(sv) : 'var(--border-strong)'} strokeWidth={sv ? 2 : Math.min(3, 1 + e.shared.length / 6)}
                    strokeDasharray={sv ? '5 4' : undefined} opacity={active ? 1 : 0.12} />
                )
              })}
            </svg>
            {nodes.map((n) => {
              const p = pos.get(n.id)!
              const dim = sel && !linked.has(n.id) && sel.id !== n.id
              return (
                <div key={n.id} data-node role="button" tabIndex={0} aria-pressed={selected === n.id}
                  aria-label={`${n.label}: ${n.variables} variables, ${n.findings} findings`}
                  onClick={() => setSelected(n.id === selected ? null : n.id)} onKeyDown={(e) => onKeyNode(e, n.id)}
                  className={cx('map-node absolute flex cursor-pointer flex-col justify-center rounded-lg border bg-surface px-3', selected === n.id ? 'border-accent' : 'border-line-strong hover:border-fg-3')}
                  style={{ left: p.x, top: p.y, width: NW, height: NH, opacity: dim ? 0.35 : 1, boxShadow: selected === n.id ? '0 0 0 3px var(--accent-soft)' : undefined }}>
                  <div className="flex items-center gap-2">
                    <span className="truncate mono text-[12px] text-fg">{n.label}</span>
                    {n.max_severity && <SevDot s={n.max_severity} className="ml-auto" />}
                  </div>
                  <div className="mt-0.5 flex items-center gap-1.5 overflow-hidden whitespace-nowrap text-[11px] text-fg-3">
                    <span>{n.kind === 'source' ? 'Source scan' : fileRoleLabel(n.kind, n.role)}</span>·<span>{n.variables} vars</span>
                    {n.findings > 0 && <>·<span style={{ color: sevVar(n.max_severity) }}>{n.findings} findings</span></>}
                  </div>
                  {(n.services.length > 0 || n.jobs.length > 0) && (
                    <div className="mt-0.5 truncate text-[10px] text-fg-3">{n.services.length ? `services: ${n.services.join(', ')}` : `jobs: ${n.jobs.join(', ')}`}</div>
                  )}
                </div>
              )
            })}
          </div>
        </div>
      </div>
      <aside className="w-full lg:w-[300px] shrink-0 overflow-auto bg-surface" aria-label="Selection details">
        {!sel ? (
          <div className="p-5 text-fg-2">
            <p className="font-medium text-fg">Select a file</p>
            <p className="mt-1 text-[12px]">Each node is a configuration file. A line connects two files that mention the same variables. Dashed coloured lines carry open drift findings.</p>
            <div className="mt-4 space-y-1">
              {g.edges.filter((e) => e.drift.length).slice(0, 8).map((e) => (
                <button key={e.id} onClick={() => setSelected(e.source)} className="flex w-full items-center gap-2 rounded px-2 py-1.5 text-left hover:bg-surface-2">
                  <SevDot s={worst(e.drift)!} />
                  <span className="mono text-[11px] truncate">{e.source.split('/').pop()} ↔ {e.target.split('/').pop()}</span>
                  <span className="ml-auto text-[11px] text-fg-3">{e.drift.length}</span>
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div>
            <div className="border-b border-line p-4">
              <p className="mono text-[13px] break-all">{sel.path || sel.label}</p>
              <p className="text-[12px] text-fg-3">{sel.kind === 'source' ? 'Application source references' : fileRoleLabel(sel.kind, sel.role)} · {sel.variables} variables</p>
              {sel.findings > 0 && sel.path && <Link to={`/app/findings?file=${encodeURIComponent(sel.path)}`} className="mt-2 inline-block text-[12px] text-accent hover:underline">{sel.findings} findings in this file →</Link>}
            </div>
            {selEdges.length === 0 && <p className="p-4 text-fg-3">No relationships with the visible files.</p>}
            {selEdges.map((e) => {
              const other = e.source === sel.id ? e.target : e.source
              return (
                <div key={e.id} className="border-b border-line p-4">
                  <p className="flex items-center justify-between gap-2"><span className="mono text-[12px] truncate">↔ {other}</span><span className="text-[11px] text-fg-3">{e.shared.length} shared</span></p>
                  {e.drift.length > 0 && (
                    <ul className="mt-2 space-y-1">
                      {e.drift.map((d) => (
                        <li key={d.finding}>
                          <button onClick={() => onOpenFinding(d.id)} className="flex w-full items-start gap-2 rounded px-1.5 py-1 text-left hover:bg-surface-2">
                            <SevDot s={d.severity} className="mt-1.5" /><span className="text-[12px]">{d.title}</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                  <div className="mt-2 flex flex-wrap gap-1">
                    {e.shared.map((v) => <span key={v} className="var !text-[11px]">{v}</span>)}
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </aside>
    </div>
  )
}

function Matrix({ g, onPickVar }: { g: Graph; onPickVar: (v: string) => void }) {
  const [onlyProblems, setOnlyProblems] = useState(false)
  const cols = g.nodes
  const rows = g.variables.filter((v) => !onlyProblems || v.findings > 0)
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center gap-3 border-b border-line px-4 py-2 text-[12px] text-fg-2">
        <label className="inline-flex items-center gap-2"><Toggle checked={onlyProblems} onChange={setOnlyProblems} label="Only variables with findings" />Only variables with findings</label>
        <span className="ml-auto flex items-center gap-3"><span><b className="text-fg font-medium">D</b> declares</span><span><b className="text-fg font-medium">R</b> references</span><span className="text-fg-3">· absent</span></span>
      </div>
      <div className="min-h-0 flex-1 overflow-auto">
        <table className="table">
          <thead>
            <tr>
              <th className="sticky left-0 z-[2] bg-surface">Variable</th>
              {cols.map((c) => <th key={c.id} className="!normal-case !tracking-normal mono !text-[11px] text-center" title={c.path}>{c.label}</th>)}
              <th className="text-right">Findings</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((v) => (
              <tr key={v.name} className="row-link sev-rule" style={{ ['--sev' as string]: sevVar(v.max_severity) }} onClick={() => onPickVar(v.name)}>
                <td className="sticky left-0 bg-surface">
                  <span className="mono text-[12px]">{v.name}</span>
                  {!v.documented && <Badge className="ml-2" tone="warn">undocumented</Badge>}
                  {v.secret_like && <Badge className="ml-1">secret-like</Badge>}
                </td>
                {cols.map((c) => {
                  const r = v.files[c.id] ?? []
                  const t = r.includes('declares') && r.includes('references') ? 'D R' : r.includes('declares') ? 'D' : r.includes('references') ? 'R' : '·'
                  return <td key={c.id} className={cx('text-center mono text-[11px]', t === '·' ? 'text-fg-3' : 'text-fg')}>{t}</td>
                })}
                <td className="text-right tabular-nums">{v.findings || <span className="text-fg-3">0</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export function MapPage() {
  const { project } = useApp()
  const nav = useNavigate()
  const [params, setParams] = useSearchParams()
  const mode = (params.get('view') ?? 'graph') as 'graph' | 'matrix'
  const { data, error, loading, reload } = useData(() => project ? api.graph(project.id) : Promise.resolve(null), [project?.id])
  if (!project) return <NoProject />
  return (
    <div className="flex h-full flex-col">
      <PageHeader title="Configuration Map" description="How your configuration files connect through shared variables, and where they disagree."
        actions={<Segmented label="View" value={mode} onChange={(v) => setParams(v === 'graph' ? {} : { view: v }, { replace: true })}
          options={[{ id: 'graph', label: 'Graph' }, { id: 'matrix', label: 'Variable matrix' }]} />} />
      {error ? <div className="p-6"><ErrorNote message={error} onRetry={reload} /></div>
        : loading && !data ? <Loading label="Building map" />
        : !data || !data.scan_id ? <Empty title="No map yet" body="The map is built from the latest completed scan." action={<Button onClick={() => nav('/app')}>Go to overview</Button>} />
        : data.nodes.length === 0 ? <Empty title="No configuration files found" body="The last scan did not discover any supported files." />
        : mode === 'graph' ? <GraphView g={data} onOpenFinding={(id) => nav(`/app/findings/${id}`)} />
        : <Matrix g={data} onPickVar={(v) => nav(`/app/findings?status=all&q=${encodeURIComponent(v)}`)} />}
    </div>
  )
}
