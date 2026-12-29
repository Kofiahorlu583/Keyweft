// Typed client for the local Keyweft API. Every state-changing request carries
// X-Keyweft-Client, which the server requires (blocks cross-site requests).

export type Severity = 'critical' | 'high' | 'medium' | 'low' | 'info'
export const SEVERITIES: Severity[] = ['critical', 'high', 'medium', 'low', 'info']
export type Category = 'missing' | 'orphaned' | 'renamed' | 'unused' | 'duplicate' | 'ci' | 'cross_file'
export const CATEGORIES: { id: Category; label: string }[] = [
  { id: 'missing', label: 'Missing' },
  { id: 'orphaned', label: 'Orphaned' },
  { id: 'renamed', label: 'Suspected rename' },
  { id: 'unused', label: 'Unused' },
  { id: 'duplicate', label: 'Duplicate' },
  { id: 'ci', label: 'CI/CD' },
  { id: 'cross_file', label: 'Cross-file' },
]
export const categoryLabel = (c: string) => CATEGORIES.find((x) => x.id === c)?.label ?? c

export interface Location { file: string; line: number; context: string }
export interface Evidence { label: string; detail: string; location: Location | null }
export interface Fix { type: string; file: string; summary: string; entry: string; service?: string }

export interface Finding {
  id: string; fingerprint: string; rule: string; category: Category; severity: Severity; title: string
  variable: string; status: 'open' | 'resolved' | 'ignored'; resolution: string | null; status_note: string | null
  first_seen: number; last_seen: number; first_scan_id: string; last_scan_id: string; status_changed_at: number
  explanation: string; impact: string; remediation: string; locations: Location[]; affected_files: string[]
  evidence: Evidence[]; confidence: number | null; environment: string; fix: Fix | null; tags: string[]
  remediations?: Remediation[]
}

export interface Remediation { id: string; finding_id: string; file: string; summary: string; status: string; created_at: number }

export interface Project {
  id: string; name: string; source_type: 'local' | 'upload' | 'demo'; display_path: string; include_source: boolean
  exclude_globs: string[]; is_demo: boolean; created_at: number; updated_at: number; last_scan_id: string | null
  finding_counts?: { open: number; resolved: number; ignored: number }
  last_scan?: { id: string; finished_at: number; summary: ScanSummary } | null
  running_scan_id?: string | null
}

export interface ScanSummary {
  files: number; source_files: number; variables: number; findings: number; suppressed: number
  by_severity: Record<Severity, number>; by_category: Record<string, number>; health: number; consistency: number
  parse_errors: number; warnings: number; skipped: number; truncated: boolean; baseline: string[]
  baseline_is_template: boolean; new?: number; resolved?: number; reopened?: number
}

export interface FileMeta {
  path: string; kind: string; role: string; env_name: string; size: number; sha256: string
  declarations: number; references: number; variables: number
  issues: { line: number; message: string; fatal: boolean }[]; services: string[]; jobs: string[]
}

export interface Scan {
  id: string; project_id: string; status: 'running' | 'completed' | 'failed' | 'cancelled'; trigger: string
  started_at: number; finished_at: number | null; stage: string | null; message: string | null; progress: number
  summary: ScanSummary | null; error: string | null; new_findings: number; resolved_findings: number; duration_ms?: number
  files?: FileMeta[]; skipped?: { path: string; reason: string }[]; issues?: { file: string; line: number; message: string; fatal: boolean }[]
}

export interface GraphNode {
  id: string; kind: string; layer: 'env' | 'runtime' | 'build' | 'ci' | 'code'; role: string; label: string; path: string
  variables: number; findings: number; max_severity: Severity | null; services: string[]; jobs: string[]
}
export interface GraphEdge {
  id: string; source: string; target: string; shared: string[]
  drift: { variable: string; finding: string; id: string; severity: Severity; title: string }[]
}
export interface VariableRow {
  name: string; files: Record<string, string[]>; secret_like: boolean; documented: boolean; findings: number
  max_severity: Severity | null
}
export interface Graph { scan_id: string | null; nodes: GraphNode[]; edges: GraphEdge[]; variables: VariableRow[] }

export interface AuditEvent { id: number; ts: number; project_id: string | null; action: string; detail: string }

export interface Overview {
  project: Project
  last_scan: { id: string; status: string; started_at: number; finished_at: number; summary: ScanSummary; duration_ms: number } | null
  files: FileMeta[]; open_by_severity: Record<Severity, number>; health: number | null
  finding_counts: { open: number; resolved: number; ignored: number }
  most_affected: { path: string; open: number }[]; latest_findings: Finding[]
  trend: { id: string; at: number; health: number; findings: number; by_severity: Record<Severity, number> }[]
  recent_scans: Scan[]; activity: AuditEvent[]
}

export interface DiffLine { op: ' ' | '+' | '-' | '…'; old: number | null; new: number | null; text: string }
export interface FixPreview { proposal_id: string; file: string; summary: string; diff: DiffLine[]; before_sha: string; notes: string[] }
export interface FileView { path: string; kind: string; role: string; lines: string[]; fully_masked: boolean }
export interface Exclusion { id: string; rule: string; variable: string; file: string; reason: string; created_at: number }
export interface Settings { extra_sensitive_tokens: string[]; scan_retention: number }
export interface Meta { version: string; rules: { id: string; category: string; summary: string }[]; limits: Record<string, number>; network: string; token_required: boolean }

export class ApiError extends Error {
  status: number
  code: string
  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

async function req<T>(method: string, url: string, body?: unknown, form?: FormData): Promise<T> {
  const headers: Record<string, string> = { 'X-Keyweft-Client': 'web' }
  let payload: BodyInit | undefined
  if (form) payload = form
  else if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  let res: Response
  try {
    res = await fetch(url, { method, headers, body: payload, credentials: 'same-origin' })
  } catch {
    throw new ApiError(0, 'network', 'Cannot reach the Keyweft API. Is the backend running on 127.0.0.1:8765?')
  }
  const text = await res.text()
  const data = text ? safeJson(text) : null
  if (!res.ok) {
    const d = (data ?? {}) as { error?: string; code?: string }
    throw new ApiError(res.status, d.code ?? 'error', d.error ?? `Request failed (${res.status})`)
  }
  return data as T
}

function safeJson(t: string): unknown {
  try { return JSON.parse(t) } catch { return null }
}

const P = (pid: string) => `/api/projects/${encodeURIComponent(pid)}`

export const api = {
  meta: () => req<Meta>('GET', '/api/meta'),
  projects: () => req<Project[]>('GET', '/api/projects'),
  project: (pid: string) => req<Project>('GET', P(pid)),
  createProject: (b: { name: string; source_type: 'local' | 'upload'; path?: string; include_source: boolean; exclude_globs: string[] }) =>
    req<Project>('POST', '/api/projects', b),
  createDemo: () => req<Project>('POST', '/api/projects/demo'),
  patchProject: (pid: string, b: Partial<Pick<Project, 'name' | 'include_source' | 'exclude_globs'>>) => req<Project>('PATCH', P(pid), b),
  deleteProject: (pid: string) => req<{ deleted: boolean }>('DELETE', P(pid)),
  upload: (pid: string, form: FormData) => req<{ accepted: string[]; rejected: { path: string; reason: string }[] }>('POST', `${P(pid)}/upload`, undefined, form),
  discover: (pid: string) => req<{ files: { path: string; kind: string; role: string; size: number }[]; skipped: { path: string; reason: string }[]; truncated: boolean }>('GET', `${P(pid)}/discover`),
  startScan: (pid: string) => req<Scan>('POST', `${P(pid)}/scans`),
  scans: (pid: string) => req<Scan[]>('GET', `${P(pid)}/scans`),
  scan: (pid: string, sid: string, full = false) => req<Scan>('GET', `${P(pid)}/scans/${sid}${full ? '?full=true' : ''}`),
  cancelScan: (pid: string, sid: string) => req<{ cancelling: boolean }>('POST', `${P(pid)}/scans/${sid}/cancel`),
  overview: (pid: string) => req<Overview>('GET', `${P(pid)}/overview`),
  graph: (pid: string) => req<Graph>('GET', `${P(pid)}/graph`),
  findings: (pid: string, params: Record<string, string>) => req<Finding[]>('GET', `${P(pid)}/findings?${new URLSearchParams(params)}`),
  finding: (pid: string, fid: string) => req<Finding>('GET', `${P(pid)}/findings/${fid}`),
  setStatus: (pid: string, fid: string, b: { status: string; note?: string; exclude_scope?: string }) =>
    req<Finding & { exclusion: Exclusion | null }>('POST', `${P(pid)}/findings/${fid}/status`, b),
  viewFile: (pid: string, path: string) => req<FileView>('GET', `${P(pid)}/files/view?${new URLSearchParams({ path })}`),
  previewFix: (pid: string, fid: string) => req<FixPreview>('POST', `${P(pid)}/findings/${fid}/remediation/preview`),
  applyFix: (pid: string, proposal_id: string) =>
    req<{ remediation_id: string; file: string; rescan_id: string | null }>('POST', `${P(pid)}/remediation/apply`, { proposal_id, approve: true }),
  undoFix: (pid: string, rid: string) => req<{ undone: boolean; rescan_id: string | null }>('POST', `${P(pid)}/remediations/${rid}/undo`),
  exclusions: (pid: string) => req<Exclusion[]>('GET', `${P(pid)}/exclusions`),
  addExclusion: (pid: string, b: { rule: string; variable: string; file: string; reason: string }) => req<Exclusion>('POST', `${P(pid)}/exclusions`, b),
  deleteExclusion: (pid: string, eid: string) => req<{ deleted: boolean }>('DELETE', `${P(pid)}/exclusions/${eid}`),
  audit: (pid?: string) => req<AuditEvent[]>('GET', `/api/audit${pid ? `?project_id=${pid}` : ''}`),
  notifications: (pid?: string) => req<AuditEvent[]>('GET', `/api/notifications${pid ? `?project_id=${pid}` : ''}`),
  settings: () => req<Settings>('GET', '/api/settings'),
  saveSettings: (s: Settings) => req<Settings>('PUT', '/api/settings', s),
  wipe: () => req<{ erased: boolean }>('DELETE', '/api/data?confirm=DELETE'),
  exportUrl: (pid: string, format: 'json' | 'csv' | 'md', status = 'open') => `${P(pid)}/export?format=${format}&status=${status}`,
}
