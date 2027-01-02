import { Check, Copy, Terminal } from 'lucide-react'
import { useState } from 'react'
import { PageHeader } from '../components/AppShell'
import { Badge, Button, Panel } from '../components/ui'
import { CLI_USAGE, GHA, GITLAB, INSTALL } from '../lib/snippets'

const CONFIG = `# .keyweft.yml (committed at the repository root)
fail_on: high          # none | info | low | medium | high | critical
strict: false          # true: fail on parse errors and any finding >= low
include_source: false  # also read app source for env lookups
exclude_paths:
  - examples/*
ignore:
  - rule: unused.*
    variable: LEGACY_*
    reason: Removed in Q3; cleanup tracked in OPS-412`

function Snippet({ code, label }: { code: string; label: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <div className="relative">
      <pre className="code overflow-auto rounded-md border border-line bg-surface-2 p-3 text-fg-2" tabIndex={0} role="region" aria-label={label}>{code}</pre>
      <Button size="sm" variant="ghost" className="absolute right-2 top-2" aria-label={`Copy ${label}`}
        icon={copied ? <Check size={12} /> : <Copy size={12} />}
        onClick={async () => { try { await navigator.clipboard.writeText(code); setCopied(true); window.setTimeout(() => setCopied(false), 1500) } catch { /* clipboard blocked */ } }}>
        {copied ? 'Copied' : 'Copy'}
      </Button>
    </div>
  )
}

export function Integrations() {
  return (
    <div>
      <PageHeader title="Integrations" description="Run Keyweft where your configuration changes: locally, in pull requests, in pipelines." />
      <div className="grid gap-4 p-4 md:p-6 xl:grid-cols-2">
        <Panel title={<span className="flex items-center gap-2"><Terminal size={14} />Keyweft CLI</span>} actions={<Badge tone="accent">Available</Badge>} bodyClass="p-4 space-y-3">
          <p className="text-fg-2">The same engine as this app, for terminals and CI. It never fails a build unless you set a policy.</p>
          <Snippet label="CLI usage" code={`${INSTALL}\n${CLI_USAGE}`} />
          <table className="table text-[12px]">
            <thead><tr><th>Exit code</th><th>Meaning</th></tr></thead>
            <tbody>
              <tr><td className="mono">0</td><td>Scan completed; policy passed or none configured</td></tr>
              <tr><td className="mono">1</td><td>Policy failed: findings at or above <span className="mono">--fail-on</span>, or parse errors with <span className="mono">--strict</span></td></tr>
              <tr><td className="mono">2</td><td>Usage or configuration error</td></tr>
            </tbody>
          </table>
        </Panel>
        <Panel title="Policy file" actions={<Badge tone="accent">Available</Badge>} bodyClass="p-4 space-y-3">
          <p className="text-fg-2">Commit a <span className="mono">.keyweft.yml</span> to share thresholds and reviewed exclusions with your team and CI.</p>
          <Snippet label="Policy file" code={CONFIG} />
        </Panel>
        <Panel title="GitHub Actions" actions={<Badge>Workflow template</Badge>} bodyClass="p-4 space-y-3">
          <p className="text-fg-2">Runs the CLI in your own runner. No GitHub App or token is involved, so nothing here needs credentials.</p>
          <Snippet label="GitHub Actions workflow" code={GHA} />
        </Panel>
        <Panel title="GitLab CI" actions={<Badge>Pipeline template</Badge>} bodyClass="p-4 space-y-3">
          <p className="text-fg-2">Same CLI, with the JSON report kept as a pipeline artifact.</p>
          <Snippet label="GitLab CI job" code={GITLAB} />
        </Panel>
        <Panel title="Repository connections" actions={<Badge>Not connected</Badge>} className="xl:col-span-2" bodyClass="p-4">
          <p className="text-fg-2">Direct GitHub and GitLab repository connections (scan on push, PR comments) are designed but <b className="text-fg font-medium">not implemented</b> in this version. Keyweft does not show a connect button for an integration that does not exist. When built, they will request read-only access to repository contents and nothing else.</p>
        </Panel>
      </div>
    </div>
  )
}
