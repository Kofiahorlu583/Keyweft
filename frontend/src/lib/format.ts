export function plural(n: number, one: string, many = one + 's'): string {
  return `${n} ${n === 1 ? one : many}`
}

export function ago(ts: number | null | undefined): string {
  if (!ts) return '—'
  const s = Math.max(0, Date.now() / 1000 - ts)
  if (s < 45) return 'just now'
  if (s < 3600) return `${Math.round(s / 60)}m ago`
  if (s < 86400) return `${Math.round(s / 3600)}h ago`
  if (s < 86400 * 30) return `${Math.round(s / 86400)}d ago`
  return new Date(ts * 1000).toLocaleDateString()
}

export function stamp(ts: number | null | undefined): string {
  if (!ts) return '—'
  return new Date(ts * 1000).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
}

export function duration(ms: number | undefined): string {
  if (ms == null) return '—'
  if (ms < 1000) return `${ms} ms`
  return `${(ms / 1000).toFixed(1)} s`
}

export function bytes(n: number): string {
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KiB`
  return `${(n / 1024 / 1024).toFixed(1)} MiB`
}

export const kindLabel: Record<string, string> = {
  dotenv: 'Env file', compose: 'Compose', dockerfile: 'Dockerfile', github_actions: 'GitHub Actions',
  gitlab_ci: 'GitLab CI', source: 'Source',
}

export function fileRoleLabel(kind: string, role: string): string {
  if (kind === 'dotenv') return role === 'template' ? 'Template' : role === 'local' ? 'Local env' : 'Environment'
  return kindLabel[kind] ?? kind
}

export function cx(...c: (string | false | null | undefined)[]): string {
  return c.filter(Boolean).join(' ')
}

export const ACTION_LABELS: Record<string, string> = {
  'scan.started': 'Scan started', 'scan.completed': 'Scan completed', 'scan.failed': 'Scan failed',
  'scan.cancelled': 'Scan cancelled', 'project.created': 'Project created', 'project.demo_created': 'Demo workspace created',
  'project.updated': 'Project updated', 'project.deleted': 'Project deleted', 'project.uploaded': 'Files uploaded',
  'finding.ignored': 'Finding ignored', 'finding.resolved': 'Finding resolved', 'finding.open': 'Finding reopened',
  'exclusion.added': 'Exclusion added', 'exclusion.removed': 'Exclusion removed',
  'remediation.applied': 'Fix applied', 'remediation.undone': 'Fix undone', 'findings.exported': 'Findings exported',
  'settings.updated': 'Settings updated', 'data.erased': 'All data erased', 'security.boundary_violation': 'Boundary violation blocked',
}
