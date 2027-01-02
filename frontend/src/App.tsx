import { useEffect } from 'react'
import { Route, Routes, useLocation } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { FindingDetail } from './pages/FindingDetail'
import { Findings } from './pages/Findings'
import { Integrations } from './pages/Integrations'
import { Landing } from './pages/Landing'
import { MapPage } from './pages/MapPage'
import { NotFound } from './pages/NotFound'
import { Onboarding } from './pages/Onboarding'
import { Overview } from './pages/Overview'
import { Projects } from './pages/Projects'
import { Scans } from './pages/Scans'
import { Settings } from './pages/Settings'

const TITLES: Record<string, string> = {
  '/welcome': 'Welcome', '/app': 'Overview', '/app/projects': 'Projects', '/app/map': 'Configuration map',
  '/app/findings': 'Findings', '/app/scans': 'Scan history', '/app/integrations': 'Integrations', '/app/settings': 'Settings',
}

export default function App() {
  const { pathname } = useLocation()
  useEffect(() => {
    const path = pathname.replace(/\/+$/, '') || '/'
    const t = TITLES[path] ?? (path.startsWith('/app/findings/') ? 'Finding' : path === '/' ? null : 'Page not found')
    document.title = t ? `${t} · Keyweft` : 'Keyweft: configuration drift detection'
  }, [pathname])
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/welcome" element={<Onboarding />} />
      <Route path="/app" element={<AppShell />}>
        <Route index element={<Overview />} />
        <Route path="projects" element={<Projects />} />
        <Route path="map" element={<MapPage />} />
        <Route path="findings" element={<Findings />} />
        <Route path="findings/:id" element={<FindingDetail />} />
        <Route path="scans" element={<Scans />} />
        <Route path="integrations" element={<Integrations />} />
        <Route path="settings" element={<Settings />} />
        <Route path="*" element={<NotFound />} />
      </Route>
      <Route path="*" element={<NotFound />} />
    </Routes>
  )
}
