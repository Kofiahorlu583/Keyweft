import { Moon, Plus, Sun, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { PageHeader } from '../components/AppShell'
import { Badge, Button, Dialog, Field, inputCls, Loading, Panel, Segmented } from '../components/ui'
import { api } from '../lib/api'
import { ACTION_LABELS, cx, stamp } from '../lib/format'
import { useApp, useData } from '../lib/state'

function SecretRules() {
  const { toast } = useApp()
  const { data } = useData(() => api.settings(), [])
  const [tokens, setTokens] = useState('')
  useEffect(() => { if (data) setTokens(data.extra_sensitive_tokens.join(', ')) }, [data])
  if (!data) return <Loading />
  const save = async () => {
    try {
      const s = await api.saveSettings({ ...data, extra_sensitive_tokens: tokens.split(',').map((t) => t.trim()).filter(Boolean) })
      setTokens(s.extra_sensitive_tokens.join(', '))
      toast({ tone: 'ok', title: 'Secret detection updated', body: 'Applies to redaction immediately and to the next scan.' })
    } catch (e) { toast({ tone: 'error', title: 'Invalid tokens', body: e instanceof Error ? e.message : 'Use letters and digits only.' }) }
  }
  return (
    <div className="space-y-3">
      <p className="text-fg-2">Keyweft treats a variable as secret-like when its name contains a sensitive token (<span className="mono">SECRET</span>, <span className="mono">TOKEN</span>, <span className="mono">PASSWORD</span>, <span className="mono">API_KEY</span>, <span className="mono">DSN</span>…), or when its value matches a known credential format: AWS, GitHub, GitLab, Slack, Stripe and Google keys, JWTs, private keys, URLs with credentials, or high-entropy strings.</p>
      <Field label="Additional sensitive name tokens" hint="Comma-separated, letters and digits. Example: INTERNAL, VAULT" htmlFor="tok">
        <div className="flex gap-2"><input id="tok" className={cx(inputCls, 'mono')} value={tokens} onChange={(e) => setTokens(e.target.value)} /><Button onClick={save}>Save</Button></div>
      </Field>
    </div>
  )
}

function Exclusions() {
  const { project, toast } = useApp()
  const { data, reload } = useData(() => project ? api.exclusions(project.id) : null, [project?.id])
  const [form, setForm] = useState({ rule: '*', variable: '', file: '*', reason: '' })
  if (!project) return <p className="text-fg-3">Select a project first.</p>
  const add = async () => {
    if (![form.rule, form.variable, form.file].some((g) => g.replaceAll('*', '').trim())) {
      toast({ tone: 'error', title: 'Invalid exclusion', body: 'This would hide every finding. Name a rule, variable or file.' })
      return
    }
    try { await api.addExclusion(project.id, { ...form, variable: form.variable || '*' }); setForm({ rule: '*', variable: '', file: '*', reason: '' }); reload(); toast({ tone: 'ok', title: 'Exclusion added', body: 'Applies from the next scan.' }) }
    catch (e) { toast({ tone: 'error', title: 'Invalid exclusion', body: e instanceof Error ? e.message : undefined }) }
  }
  return (
    <div className="space-y-3">
      <p className="text-fg-2">Glob patterns. Matching findings are suppressed on future scans of <b className="text-fg font-medium">{project.name}</b> and counted as suppressed.</p>
      <div className="overflow-x-auto rounded-md border border-line">
        <table className="table">
          <thead><tr><th>Rule</th><th>Variable</th><th>File</th><th>Reason</th><th /></tr></thead>
          <tbody>
            {data?.length === 0 && <tr><td colSpan={5} className="text-fg-3">No exclusions.</td></tr>}
            {data?.map((x) => (
              <tr key={x.id}>
                <td className="mono text-[12px]">{x.rule}</td><td className="mono text-[12px]">{x.variable}</td><td className="mono text-[12px]">{x.file}</td>
                <td className="text-fg-2 text-[12px]">{x.reason || '—'}</td>
                <td className="text-right"><Button size="sm" variant="ghost" aria-label="Remove exclusion" icon={<Trash2 size={12} />} onClick={async () => { await api.deleteExclusion(project.id, x.id); reload() }} /></td>
              </tr>
            ))}
            <tr>
              <td><input aria-label="Rule glob" className={cx(inputCls, 'mono h-7')} value={form.rule} onChange={(e) => setForm({ ...form, rule: e.target.value })} /></td>
              <td><input aria-label="Variable glob" className={cx(inputCls, 'mono h-7')} placeholder="LEGACY_*" value={form.variable} onChange={(e) => setForm({ ...form, variable: e.target.value })} /></td>
              <td><input aria-label="File glob" className={cx(inputCls, 'mono h-7')} value={form.file} onChange={(e) => setForm({ ...form, file: e.target.value })} /></td>
              <td><input aria-label="Reason" className={cx(inputCls, 'h-7')} placeholder="Why" value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} /></td>
              <td className="text-right"><Button size="sm" onClick={add} icon={<Plus size={12} />}>Add</Button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  )
}

function DataControls() {
  const { reloadProjects, toast } = useApp()
  const [open, setOpen] = useState(false)
  const [text, setText] = useState('')
  const wipe = async () => {
    try { await api.wipe(); setOpen(false); await reloadProjects(); toast({ tone: 'ok', title: 'All Keyweft data erased' }) }
    catch (e) { toast({ tone: 'error', title: 'Erase failed', body: e instanceof Error ? e.message : undefined }) }
  }
  return (
    <div className="space-y-3">
      <div className="grid gap-3 md:grid-cols-3 text-[12px]">
        <div className="rounded-md border border-line p-3"><p className="font-medium text-fg mb-1">Stored locally</p><p className="text-fg-2">Project names and paths, file paths, sizes and hashes, variable <i>names</i>, findings, exclusions, audit events. Stored in SQLite in Keyweft's data directory.</p></div>
        <div className="rounded-md border border-line p-3"><p className="font-medium text-fg mb-1">Never stored</p><p className="text-fg-2">Variable values. Files are re-read and redacted each time you view them; real <span className="mono">.env</span> files show every value masked.</p></div>
        <div className="rounded-md border border-line p-3"><p className="font-medium text-fg mb-1">Never sent</p><p className="text-fg-2">Keyweft makes no outbound network requests. No telemetry, no AI services, no font CDNs.</p></div>
      </div>
      <p className="text-[12px] text-fg-3">Uploaded folders and remediation backups are kept in the data directory with owner-only permissions and deleted with their project.</p>
      <Button variant="danger" icon={<Trash2 size={13} />} onClick={() => { setText(''); setOpen(true) }}>Erase all Keyweft data</Button>
      <Dialog open={open} onClose={() => setOpen(false)} title="Erase all data"
        footer={<><Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button><Button variant="danger" disabled={text !== 'DELETE'} onClick={wipe}>Erase everything</Button></>}>
        <div className="space-y-3">
          <p>Deletes every project, scan, finding, exclusion, upload, backup and audit entry. Local project folders are not touched. This cannot be undone.</p>
          <Field label="Type DELETE to confirm" htmlFor="wipe"><input id="wipe" className={inputCls} value={text} onChange={(e) => setText(e.target.value)} /></Field>
        </div>
      </Dialog>
    </div>
  )
}

function AuditLog() {
  const { project } = useApp()
  const { data } = useData(() => api.audit(project?.id), [project?.id])
  if (!data) return <Loading />
  return (
    <div tabIndex={0} role="region" aria-label="Audit log" className="max-h-[360px] overflow-auto rounded-md border border-line">
      <table className="table">
        <thead><tr><th>When</th><th>Event</th><th>Detail</th></tr></thead>
        <tbody>
          {data.map((a) => (
            <tr key={a.id}><td className="whitespace-nowrap text-[12px] text-fg-2">{stamp(a.ts)}</td><td className="whitespace-nowrap">{ACTION_LABELS[a.action] ?? a.action}</td><td className="text-[12px] text-fg-2">{a.detail}</td></tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Settings() {
  const { theme, setTheme } = useApp()
  const { data: meta } = useData(() => api.meta(), [])
  return (
    <div>
      <PageHeader title="Settings" description="Appearance, detection rules, exclusions, data retention and the audit trail." />
      <div className="mx-auto max-w-5xl space-y-4 p-4 md:p-6">
        <Panel title="Appearance" bodyClass="p-4 flex items-center justify-between gap-4">
          <span className="text-fg-2">Theme</span>
          <Segmented label="Theme" value={theme} onChange={setTheme} options={[{ id: 'dark', label: <><Moon size={12} />Dark</> }, { id: 'light', label: <><Sun size={12} />Light</> }]} />
        </Panel>
        <Panel title="Secret detection" bodyClass="p-4"><SecretRules /></Panel>
        <Panel title="Exclusions" bodyClass="p-4"><Exclusions /></Panel>
        <Panel title="Data & privacy" bodyClass="p-4"><DataControls /></Panel>
        <Panel title="Audit log" bodyClass="p-4"><AuditLog /></Panel>
        {meta && (
          <Panel title="Detection rules" actions={<Badge>v{meta.version}</Badge>} bodyClass="overflow-x-auto">
            <table className="table">
              <thead><tr><th>Rule</th><th>Category</th><th>What it detects</th></tr></thead>
              <tbody>{meta.rules.map((r) => <tr key={r.id}><td className="mono text-[12px]">{r.id}</td><td className="text-fg-2">{r.category}</td><td>{r.summary}</td></tr>)}</tbody>
            </table>
            <p className="border-t border-line px-4 py-2 text-[12px] text-fg-3">Limits: {meta.limits.max_file_kib} KiB per file · {meta.limits.max_config_files} config files · depth {meta.limits.max_depth} · {meta.limits.max_total_mib} MiB per scan. {meta.network}</p>
          </Panel>
        )}
      </div>
    </div>
  )
}
