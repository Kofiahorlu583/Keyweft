import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { FindingDetail } from './pages/FindingDetail'
import { Findings } from './pages/Findings'
import { Integrations } from './pages/Integrations'
import { Landing } from './pages/Landing'
import { MapPage } from './pages/MapPage'
import { Onboarding } from './pages/Onboarding'
import { Overview } from './pages/Overview'
import { Projects } from './pages/Projects'
import { Scans } from './pages/Scans'
import { Settings } from './pages/Settings'

export default function App() {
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
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
