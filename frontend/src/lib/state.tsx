import { plural } from './format'
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api, ApiError, type Project, type Scan } from './api'

type Theme = 'dark' | 'light'
export interface Toast { id: number; tone: 'ok' | 'error' | 'info'; title: string; body?: string }

interface AppState {
  theme: Theme
  setTheme: (t: Theme) => void
  projects: Project[] | null
  projectsError: string | null
  project: Project | null
  projectId: string | null
  selectProject: (id: string) => void
  reloadProjects: () => Promise<Project[]>
  activeScan: Scan | null
  startScan: (pid?: string) => Promise<void>
  cancelScan: () => Promise<void>
  watchScan: (pid: string, sid: string) => void
  /** Increments whenever data may have changed (scan finished, status changed). Pages refetch on change. */
  version: number
  bump: () => void
  toasts: Toast[]
  toast: (t: Omit<Toast, 'id'>) => void
  dismiss: (id: number) => void
}

const Ctx = createContext<AppState | null>(null)

// Only non-sensitive UI preferences are stored in the browser: theme and the selected project id.
const LS_THEME = 'keyweft.theme'
const LS_PROJECT = 'keyweft.project'

export function AppProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<Theme>(() => (localStorage.getItem(LS_THEME) as Theme) || 'dark')
  const [projects, setProjects] = useState<Project[] | null>(null)
  const [projectsError, setProjectsError] = useState<string | null>(null)
  const [projectId, setProjectId] = useState<string | null>(() => localStorage.getItem(LS_PROJECT))
  const [activeScan, setActiveScan] = useState<Scan | null>(null)
  const [version, setVersion] = useState(0)
  const [toasts, setToasts] = useState<Toast[]>([])
  const toastId = useRef(1)
  const pollRef = useRef<number | null>(null)

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem(LS_THEME, theme)
  }, [theme])

  const toast = useCallback((t: Omit<Toast, 'id'>) => {
    const id = toastId.current++
    setToasts((xs) => [...xs.slice(-3), { ...t, id }])
    window.setTimeout(() => setToasts((xs) => xs.filter((x) => x.id !== id)), t.tone === 'error' ? 7000 : 4500)
  }, [])
  const dismiss = useCallback((id: number) => setToasts((xs) => xs.filter((x) => x.id !== id)), [])
  const bump = useCallback(() => setVersion((v) => v + 1), [])

  const reloadProjects = useCallback(async () => {
    try {
      const ps = await api.projects()
      setProjects(ps)
      setProjectsError(null)
      return ps
    } catch (e) {
      setProjectsError(e instanceof ApiError ? e.message : 'Failed to load projects')
      setProjects([])
      return []
    }
  }, [])

  useEffect(() => { void reloadProjects() }, [reloadProjects])

  // Keep the selection valid.
  useEffect(() => {
    if (!projects) return
    if (projects.length === 0) { setProjectId(null); return }
    if (!projectId || !projects.some((p) => p.id === projectId)) setProjectId(projects[0].id)
  }, [projects, projectId])

  useEffect(() => {
    if (projectId) localStorage.setItem(LS_PROJECT, projectId)
    else localStorage.removeItem(LS_PROJECT)
  }, [projectId])

  const stopPoll = () => { if (pollRef.current) { window.clearTimeout(pollRef.current); pollRef.current = null } }

  const watchScan = useCallback((pid: string, sid: string) => {
    stopPoll()
    const tick = async () => {
      try {
        const s = await api.scan(pid, sid)
        setActiveScan(s)
        if (s.status === 'running') { pollRef.current = window.setTimeout(tick, 250); return }
        pollRef.current = null
        await reloadProjects()
        setVersion((v) => v + 1)
        if (s.status === 'completed' && s.summary) {
          const sm = s.summary
          toast({ tone: 'ok', title: 'Scan complete', body: `${plural(sm.files, 'file')} · ${plural(sm.findings, 'finding')}${sm.new ? ` · ${sm.new} new` : ''}${sm.resolved ? ` · ${sm.resolved} resolved` : ''}` })
        } else if (s.status === 'cancelled') toast({ tone: 'info', title: 'Scan cancelled' })
        else if (s.status === 'failed') toast({ tone: 'error', title: 'Scan failed', body: s.error ?? undefined })
        window.setTimeout(() => setActiveScan((cur) => (cur?.id === s.id && cur.status !== 'running' ? null : cur)), 1600)
      } catch (e) {
        pollRef.current = null
        setActiveScan(null)
        toast({ tone: 'error', title: 'Lost track of scan', body: e instanceof Error ? e.message : undefined })
      }
    }
    void tick()
  }, [reloadProjects, toast])

  // Resume watching a scan that is running when the app loads.
  useEffect(() => {
    const running = projects?.find((p) => p.running_scan_id)
    if (running?.running_scan_id && !activeScan) watchScan(running.id, running.running_scan_id)
  }, [projects]) // eslint-disable-line react-hooks/exhaustive-deps

  const startScan = useCallback(async (pid?: string) => {
    const target = pid ?? projectId
    if (!target) return
    try {
      const s = await api.startScan(target)
      setActiveScan(s)
      watchScan(target, s.id)
    } catch (e) {
      toast({ tone: 'error', title: 'Could not start scan', body: e instanceof Error ? e.message : undefined })
    }
  }, [projectId, watchScan, toast])

  const cancelScan = useCallback(async () => {
    if (!activeScan || activeScan.status !== 'running') return
    try { await api.cancelScan(activeScan.project_id, activeScan.id) } catch (e) {
      toast({ tone: 'error', title: 'Could not cancel', body: e instanceof Error ? e.message : undefined })
    }
  }, [activeScan, toast])

  useEffect(() => () => stopPoll(), [])

  const project = useMemo(() => projects?.find((p) => p.id === projectId) ?? null, [projects, projectId])

  const value: AppState = {
    theme, setTheme: setThemeState, projects, projectsError, project, projectId,
    selectProject: (id) => setProjectId(id), reloadProjects, activeScan, startScan, cancelScan, watchScan,
    version, bump, toasts, toast, dismiss,
  }
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useApp(): AppState {
  const v = useContext(Ctx)
  if (!v) throw new Error('useApp outside provider')
  return v
}

/** Fetch helper bound to the app's data version. Return null from `load` while there is nothing to ask for yet. */
export function useData<T>(load: () => Promise<T> | null, deps: unknown[]): { data: T | null; error: string | null; loading: boolean; reload: () => void } {
  const { version } = useApp()
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [nonce, setNonce] = useState(0)
  useEffect(() => {
    let alive = true
    setLoading(true)
    const request = load()
    if (!request) return
    request.then((d) => { if (alive) { setData(d); setError(null) } })
      .catch((e) => { if (alive) setError(e instanceof Error ? e.message : 'Request failed') })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [...deps, version, nonce]) // eslint-disable-line react-hooks/exhaustive-deps
  return { data, error, loading, reload: () => setNonce((n) => n + 1) }
}
