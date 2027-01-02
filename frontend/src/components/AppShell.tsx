import {
  Bell, ChevronsUpDown, Clock3, FolderGit2, LayoutDashboard, Menu as MenuIcon, Moon, Network, Play, Plug, Plus, Search,
  Settings as SettingsIcon, ShieldAlert, Square, Sun, X,
} from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api, type AuditEvent } from '../lib/api'
import { ACTION_LABELS, ago, cx } from '../lib/format'
import { useApp } from '../lib/state'
import { Mark, Weave } from './Logo'
import { Button, Kbd, Menu, MenuItem, Tip, Toasts } from './ui'

const NAV = [
  { to: '/app', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/app/projects', label: 'Projects', icon: FolderGit2 },
  { to: '/app/map', label: 'Configuration Map', icon: Network },
  { to: '/app/findings', label: 'Findings', icon: ShieldAlert },
  { to: '/app/scans', label: 'Scan History', icon: Clock3 },
  { to: '/app/integrations', label: 'Integrations', icon: Plug },
  { to: '/app/settings', label: 'Settings', icon: SettingsIcon },
]

function Sidebar({ compact, onNavigate }: { compact: boolean; onNavigate?: () => void }) {
  const { project } = useApp()
  const open = project?.finding_counts?.open ?? 0
  return (
    <nav aria-label="Primary" className="flex h-full flex-col bg-sidebar border-r border-line" style={{ ['--mark-bg' as string]: 'var(--bg-sidebar)' }}>
      <div className={cx('flex h-12 items-center border-b border-line', compact ? 'justify-center' : 'px-4')}>
        <NavLink to="/" className="inline-flex items-center gap-2 text-fg" aria-label="Keyweft home">
          <Mark size={20} />
          {!compact && <span className="text-[14px] font-semibold tracking-[-0.01em]">Keyweft</span>}
        </NavLink>
      </div>
      <ul className="flex-1 space-y-0.5 p-2">
        {NAV.map(({ to, label, icon: Icon, end }) => {
          const link = (
            <NavLink to={to} end={end} onClick={onNavigate}
              className={({ isActive }) => cx('group relative flex h-8 items-center gap-2.5 rounded-md text-[13px] transition-colors',
                compact ? 'w-10 justify-center' : 'px-2.5',
                isActive ? 'bg-surface-2 text-fg' : 'text-fg-2 hover:bg-surface-2/60 hover:text-fg')}>
              {({ isActive }) => (
                <>
                  {isActive && <span className="absolute -left-2 top-1.5 bottom-1.5 w-[2px] rounded-full bg-accent" />}
                  <Icon size={15} strokeWidth={1.75} className={isActive ? 'text-fg' : 'text-fg-3 group-hover:text-fg-2'} />
                  {!compact && <span className="flex-1">{label}</span>}
                  {!compact && label === 'Findings' && open > 0 && <span className="text-[11px] tabular-nums text-fg-3">{open}</span>}
                </>
              )}
            </NavLink>
          )
          return <li key={to}>{compact ? <Tip text={label}>{link}</Tip> : link}</li>
        })}
      </ul>
      {!compact && (
        <div className="m-2 rounded-md border border-line p-3 text-[12px] text-fg-3">
          <p className="text-fg-2 font-medium mb-0.5">Local-first</p>
          Scans run on this machine. Values are never stored or sent anywhere.
        </div>
      )}
    </nav>
  )
}

function ProjectSwitcher() {
  const { projects, project, selectProject } = useApp()
  const nav = useNavigate()
  return (
    <Menu label="Projects" className="min-w-0" trigger={({ toggle, open }) => (
      <button onClick={toggle} aria-expanded={open} aria-haspopup="menu" className="flex h-8 max-w-[min(260px,100%)] min-w-0 items-center gap-2 rounded-md px-2 hover:bg-surface-2 text-left">
        <span className="grid size-5 shrink-0 place-items-center rounded bg-surface-3 text-[10px] font-semibold text-fg-2">{project?.name.slice(0, 1).toUpperCase() ?? '–'}</span>
        <span className="truncate font-medium">{project?.name ?? 'No project'}</span>
        {project?.is_demo && <span className="hidden sm:inline text-[10px] uppercase tracking-wider text-medium border border-line rounded px-1">Demo</span>}
        <ChevronsUpDown size={13} className="text-fg-3 shrink-0" />
      </button>
    )}>
      {(close) => (
        <>
          <p className="label px-3 pt-1.5 pb-1">Projects</p>
          {projects?.map((p) => (
            <MenuItem key={p.id} active={p.id === project?.id} onSelect={() => { selectProject(p.id); close() }}
              hint={p.finding_counts?.open ? `${p.finding_counts.open} open` : undefined}>
              {p.name}
            </MenuItem>
          ))}
          <div className="my-1 border-t border-line" />
          <MenuItem icon={<Plus size={14} />} onSelect={() => { close(); nav('/app/projects?new=1') }}>New project</MenuItem>
        </>
      )}
    </Menu>
  )
}

function GlobalSearch() {
  const nav = useNavigate()
  const loc = useLocation()
  const [q, setQ] = useState('')
  const ref = useRef<HTMLInputElement>(null)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement
      if (e.key === '/' && !['INPUT', 'TEXTAREA'].includes(t.tagName)) { e.preventDefault(); ref.current?.focus() }
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [])
  useEffect(() => { if (!loc.pathname.startsWith('/app/findings')) setQ('') }, [loc.pathname])
  return (
    <form role="search" className="relative hidden md:block w-full max-w-[320px]"
      onSubmit={(e) => { e.preventDefault(); nav(`/app/findings?status=all&q=${encodeURIComponent(q.trim())}`); ref.current?.blur() }}>
      <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-fg-3" />
      <input ref={ref} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search variables & findings"
        aria-label="Search variables and findings"
        className="h-8 w-full rounded-md border border-line bg-surface pl-8 pr-8 text-[13px] placeholder:text-fg-3 outline-none focus:border-line-strong" />
      <span className="absolute right-2 top-1/2 -translate-y-1/2"><Kbd>/</Kbd></span>
    </form>
  )
}

const LS_SEEN = 'keyweft.notifications.seen'
function Notifications() {
  const { projectId, version } = useApp()
  const [items, setItems] = useState<AuditEvent[]>([])
  const [seen, setSeen] = useState(() => Number(localStorage.getItem(LS_SEEN) || 0))
  useEffect(() => { api.notifications(projectId ?? undefined).then(setItems).catch(() => setItems([])) }, [projectId, version])
  const unread = items.filter((i) => i.ts > seen).length
  return (
    <Menu label="Notifications" align="right" trigger={({ toggle, open }) => (
      <button onClick={() => { toggle(); if (!open && items[0]) { localStorage.setItem(LS_SEEN, String(items[0].ts)); setSeen(items[0].ts) } }}
        className="relative grid size-8 place-items-center rounded-md text-fg-2 hover:bg-surface-2 hover:text-fg" aria-label={`Notifications${unread ? ` (${unread} unread)` : ''}`}>
        <Bell size={15} />
        {unread > 0 && <span className="absolute right-1.5 top-1.5 size-1.5 rounded-full bg-accent" />}
      </button>
    )}>
      {() => (
        <div className="w-[320px]">
          <p className="label px-3 pt-1.5 pb-1">Activity</p>
          {items.length === 0 && <p className="px-3 py-4 text-fg-3">Nothing yet. Run a scan to see activity here.</p>}
          {items.slice(0, 8).map((i) => (
            <div key={i.id} className="px-3 py-2 border-t border-line first:border-0">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium text-[12px]">{ACTION_LABELS[i.action] ?? i.action}</span>
                <span className="text-[11px] text-fg-3">{ago(i.ts)}</span>
              </div>
              <p className="text-[12px] text-fg-2 truncate">{i.detail}</p>
            </div>
          ))}
        </div>
      )}
    </Menu>
  )
}

function ProfileMenu() {
  const { theme, setTheme } = useApp()
  const nav = useNavigate()
  return (
    <Menu label="Account" align="right" trigger={({ toggle }) => (
      <button onClick={toggle} className="grid size-8 place-items-center rounded-full hover:bg-surface-2" aria-label="Account menu">
        <span className="grid size-6 place-items-center rounded-full bg-surface-3 text-[11px] font-semibold text-fg-2">L</span>
      </button>
    )}>
      {(close) => (
        <>
          <div className="px-3 py-2 border-b border-line mb-1">
            <p className="font-medium">Local user</p>
            <p className="text-[12px] text-fg-3">Single-user mode · no account</p>
          </div>
          <MenuItem icon={theme === 'dark' ? <Sun size={14} /> : <Moon size={14} />} onSelect={() => { setTheme(theme === 'dark' ? 'light' : 'dark'); close() }}>
            {theme === 'dark' ? 'Light theme' : 'Dark theme'}
          </MenuItem>
          <MenuItem icon={<SettingsIcon size={14} />} onSelect={() => { close(); nav('/app/settings') }}>Settings</MenuItem>
          <MenuItem icon={<Play size={14} />} onSelect={() => { close(); nav('/welcome') }}>Replay onboarding</MenuItem>
          <MenuItem icon={<Mark size={14} />} onSelect={() => { close(); nav('/') }}>Keyweft home</MenuItem>
        </>
      )}
    </Menu>
  )
}

function ScanButton() {
  const { project, activeScan, startScan, cancelScan } = useApp()
  const running = activeScan?.status === 'running' && activeScan.project_id === project?.id
  if (running) return <Button size="md" variant="secondary" onClick={cancelScan} icon={<Square size={12} />} aria-label="Cancel scan">Cancel</Button>
  return <Button variant="primary" disabled={!project} onClick={() => startScan()} icon={<Play size={13} />}>Scan</Button>
}

function ScanStrip() {
  const { activeScan, projects } = useApp()
  if (!activeScan) return null
  const p = projects?.find((x) => x.id === activeScan.project_id)
  const done = activeScan.status !== 'running'
  return (
    <div className="border-b border-line bg-surface px-4 py-2" role="status" aria-live="polite">
      <div className="flex items-center gap-3 text-[12px]">
        {!done ? <Weave size={14} label="Scanning" /> : <span className="size-1.5 rounded-full bg-accent" />}
        <span className="text-fg">{done ? (activeScan.status === 'completed' ? 'Scan complete' : `Scan ${activeScan.status}`) : activeScan.message || 'Scanning…'}</span>
        <span className="text-fg-3 hidden sm:inline">{p?.name}</span>
        <span className="ml-auto tabular-nums text-fg-3">{Math.round((activeScan.progress || 0) * 100)}%</span>
      </div>
      <div className="bar mt-1.5"><span style={{ width: `${Math.round((activeScan.progress || 0) * 100)}%` }} /></div>
    </div>
  )
}

export function AppShell() {
  const { projects, projectsError } = useApp()
  const [drawer, setDrawer] = useState(false)
  const loc = useLocation()
  const nav = useNavigate()
  useEffect(() => setDrawer(false), [loc.pathname])
  // First visit with no projects → onboarding.
  useEffect(() => {
    if (projects && projects.length === 0 && !projectsError && !localStorage.getItem('keyweft.onboarded') && loc.pathname === '/app') nav('/welcome')
  }, [projects, projectsError, loc.pathname, nav])

  return (
    <div className="flex h-full">
      <aside className="hidden lg:block w-[228px] shrink-0"><Sidebar compact={false} /></aside>
      <aside className="hidden md:block lg:hidden w-[56px] shrink-0"><Sidebar compact /></aside>
      {drawer && (
        <div className="overlay !place-items-stretch !p-0 md:hidden" onMouseDown={(e) => { if (e.target === e.currentTarget) setDrawer(false) }}>
          <div className="rise h-full w-[260px]"><Sidebar compact={false} onNavigate={() => setDrawer(false)} /></div>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center gap-2 border-b border-line bg-bg px-3 md:px-4">
          <button className="md:hidden grid size-8 place-items-center rounded-md hover:bg-surface-2" onClick={() => setDrawer(true)} aria-label="Open navigation">
            {drawer ? <X size={16} /> : <MenuIcon size={16} />}
          </button>
          <ProjectSwitcher />
          <div className="flex flex-1 justify-center px-0 md:px-2"><GlobalSearch /></div>
          <ScanButton />
          <Notifications />
          <ProfileMenu />
        </header>
        <ScanStrip />
        <main className="min-h-0 flex-1 overflow-auto">
          {projectsError ? <BackendDown message={projectsError} /> : <Outlet />}
        </main>
      </div>
      <Toasts />
    </div>
  )
}

function BackendDown({ message }: { message: string }) {
  const { reloadProjects } = useApp()
  return (
    <div className="mx-auto max-w-lg p-10">
      <div className="panel p-6">
        <p className="font-medium text-[14px]">The Keyweft API is not reachable</p>
        <p className="mt-1 text-fg-2">{message}</p>
        <pre className="mt-4 rounded-md bg-surface-2 p-3 code text-fg-2">cd backend{'\n'}python -m keyweft serve</pre>
        <Button className="mt-4" onClick={() => reloadProjects()}>Try again</Button>
      </div>
    </div>
  )
}

export function PageHeader({ title, description, actions, children }: { title: ReactNode; description?: ReactNode; actions?: ReactNode; children?: ReactNode }) {
  return (
    <div className="border-b border-line px-4 md:px-6 pt-5 pb-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-[18px] font-semibold tracking-[-0.01em]">{title}</h1>
          {description && <p className="mt-0.5 text-fg-2">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
      </div>
      {children}
    </div>
  )
}
