import {
  ArrowRight, Boxes, Check, ChevronDown, Code2, Container, FileCode2, FileKey2, GitBranch, GitPullRequest, HardDrive, Lock,
  Moon, Network, ScanSearch, ShieldCheck, Sun, Terminal, Undo2, Workflow,
} from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Mark, Wordmark } from '../components/Logo'
import { SevBadge, SevDot } from '../components/ui'
import type { Severity } from '../lib/api'
import { cx } from '../lib/format'
import { GHA, INSTALL } from '../lib/snippets'
import { useApp } from '../lib/state'

// Everything shown here comes from the bundled demo workspace ("Acme Orders API"),
// so the preview and examples match what a first scan actually produces.

const NAV = [
  { href: '#how', label: 'How it works' },
  { href: '#drift', label: 'Drift types' },
  { href: '#ci', label: 'CI/CD' },
  { href: '#security', label: 'Security' },
  { href: '#faq', label: 'FAQ' },
]

export function Landing() {
  const { theme, setTheme } = useApp()
  return (
    <div className="min-h-full bg-bg text-fg" style={{ ['--mark-bg' as string]: 'var(--bg)' }}>
      <header className="sticky top-0 z-30 border-b border-line bg-[color-mix(in_srgb,var(--bg)_85%,transparent)] backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-6 px-5">
          <Link to="/" aria-label="Keyweft home"><Wordmark /></Link>
          <nav aria-label="Sections" className="hidden md:flex items-center gap-5 text-[13px] text-fg-2">
            {NAV.map((n) => <a key={n.href} href={n.href} className="hover:text-fg">{n.label}</a>)}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <button onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')} aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}
              className="grid size-8 place-items-center rounded-md text-fg-2 hover:bg-surface-2 hover:text-fg">
              {theme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
            </button>
            <Link to="/app" className="hidden sm:inline-flex h-8 items-center rounded-md px-3 text-fg-2 hover:text-fg">Open app</Link>
            <Link to="/welcome" className="inline-flex h-8 items-center gap-1.5 rounded-md bg-accent px-3 font-medium text-accent-ink hover:brightness-110">
              Analyze a project
            </Link>
          </div>
        </div>
      </header>

      <main>
        <Hero />
        <HowItWorks />
        <Sources />
        <DriftTypes />
        <Examples />
        <CiCd />
        <Security />
        <WorkflowSection />
        <Faq />
        <FinalCta />
      </main>
      <Footer />
    </div>
  )
}

/* ------------------------------------------------------------------ building blocks */

function Section({ id, eyebrow, title, intro, children, className }: { id?: string; eyebrow: string; title: string; intro?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section id={id} className={cx('scroll-mt-16 border-t border-line', className)}>
      <div className="mx-auto max-w-6xl px-5 py-20 md:py-24">
        <p className="label" style={{ color: 'var(--accent)' }}>{eyebrow}</p>
        <h2 className="mt-2 max-w-2xl text-[28px] md:text-[32px] font-semibold leading-[1.15] tracking-[-0.02em]">{title}</h2>
        {intro && <p className="mt-3 max-w-2xl text-[15px] leading-relaxed text-fg-2">{intro}</p>}
        <div className="mt-10">{children}</div>
      </div>
    </section>
  )
}

function Card({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cx('rounded-lg border border-line bg-surface', className)}>{children}</div>
}

function IconTile({ children }: { children: ReactNode }) {
  return <span className="grid size-8 shrink-0 place-items-center rounded-md border border-line bg-surface-2 text-accent">{children}</span>
}

function CodeBlock({ code, title }: { code: string; title: string }) {
  return (
    <Card className="overflow-hidden">
      <div className="flex items-center gap-2 border-b border-line px-3 py-2 text-[12px] text-fg-3"><FileCode2 size={13} />{title}</div>
      <pre tabIndex={0} role="region" aria-label="Code example" className="mono overflow-x-auto p-4 text-[12px] leading-[1.7] text-fg-2"><code>{code}</code></pre>
    </Card>
  )
}

/* ------------------------------------------------------------------ hero */

function Hero() {
  return (
    <section className="relative overflow-hidden">
      <div className="grid-bg absolute inset-0 [mask-image:linear-gradient(to_bottom,black,transparent_85%)]" aria-hidden />
      <div className="relative mx-auto max-w-6xl px-5 pt-16 md:pt-24 pb-16">
        <div className="max-w-3xl">
          <p className="inline-flex items-center gap-2 rounded-full border border-line bg-surface px-3 py-1 text-[12px] text-fg-2">
            <span className="size-1.5 rounded-full bg-accent" />Local-first · static analysis · nothing leaves your machine
          </p>
          <h1 className="mt-5 text-[38px] sm:text-[48px] md:text-[56px] font-semibold leading-[1.05] tracking-[-0.03em]">
            Your configurations should never fall out of sync.
          </h1>
          <p className="mt-5 max-w-2xl text-[16px] md:text-[17px] leading-relaxed text-fg-2">
            Keyweft maps the relationships between your environment variables, Docker configurations, and CI pipelines to catch configuration drift before it breaks your deployments.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to="/welcome" className="inline-flex h-10 items-center gap-1.5 rounded-md bg-accent px-5 font-medium text-accent-ink hover:brightness-110">
              Analyze a project <ArrowRight size={15} />
            </Link>
            <a href="#how" className="inline-flex h-10 items-center rounded-md border border-line-strong bg-surface px-5 hover:bg-surface-2">See how it works</a>
          </div>
        </div>
        <ProductPreview />
      </div>
    </section>
  )
}

const PREVIEW_ROWS: { s: Severity; title: string; meta: string }[] = [
  { s: 'high', title: 'DB_CONNECTION_URL is referenced in Compose but not declared in .env.example', meta: 'orphaned.compose' },
  { s: 'high', title: 'JWT_SECRET is missing from Docker Compose', meta: 'missing.compose' },
  { s: 'high', title: "CI job 'deploy' runs Docker but does not provide POSTGRES_PASSWORD", meta: 'ci.compose_input_missing' },
  { s: 'medium', title: 'Suspected rename: DATABASE_URL → DB_CONNECTION_URL · 91%', meta: 'renamed.suspected' },
  { s: 'medium', title: 'LOG_LEVEL is declared 2× in .env.example', meta: 'duplicate.declaration' },
  { s: 'low', title: 'LEGACY_REPORTS_BUCKET is declared but never used', meta: 'unused.confirmed' },
]

function ProductPreview() {
  return (
    <figure className="mt-14 md:mt-16">
      <div className="overflow-hidden rounded-xl border border-line-strong bg-surface shadow-[var(--shadow)]">
        <div className="flex items-center gap-2 border-b border-line bg-bg-sidebar px-4 h-10">
          <span className="flex gap-1.5" aria-hidden>{[0, 1, 2].map((i) => <span key={i} className="size-2.5 rounded-full bg-surface-3" />)}</span>
          <span className="ml-3 flex items-center gap-2 text-[12px] text-fg-2"><Mark size={14} />Acme Orders API <span className="rounded border border-line px-1 text-[10px] text-fg-3">DEMO</span></span>
          <span className="ml-auto hidden sm:inline text-[11px] text-fg-3">4 files · 28 variables · scanned in 18 ms</span>
        </div>
        <div className="grid md:grid-cols-[1fr_300px]">
          <div className="min-w-0 border-b md:border-b-0 md:border-r border-line">
            <div className="grid grid-cols-3 border-b border-line">
              <Stat label="Health" value="51" tone="var(--high)" />
              <Stat label="Open findings" value="17" />
              <Stat label="Critical + high" value="6" tone="var(--high)" />
            </div>
            <ul className="divide-y divide-line" aria-label="Example findings">
              {PREVIEW_ROWS.map((r) => (
                <li key={r.title} className="flex items-center gap-3 px-4 py-2.5">
                  <span className="w-[68px] shrink-0"><SevBadge s={r.s} /></span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[13px]">{r.title}</span>
                    <span className="mono block text-[11px] text-fg-3">{r.meta}</span>
                  </span>
                </li>
              ))}
            </ul>
          </div>
          <MiniMap />
        </div>
      </div>
      <figcaption className="mt-3 text-center text-[12px] text-fg-3">A first scan of the bundled demo workspace, the same one you can open from onboarding.</figcaption>
    </figure>
  )
}

function Stat({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <div className="px-4 py-3 border-r border-line last:border-r-0">
      <p className="label">{label}</p>
      <p className="mt-1 text-[22px] font-semibold tabular-nums" style={{ color: tone }}>{value}</p>
    </div>
  )
}

function MiniMap() {
  const nodes = [
    { id: 'env', label: '.env.example', x: 20, y: 24, s: 'high' as Severity },
    { id: 'compose', label: 'docker-compose.yml', x: 20, y: 104, s: 'high' as Severity },
    { id: 'docker', label: 'Dockerfile', x: 150, y: 184, s: 'medium' as Severity },
    { id: 'ci', label: 'deploy.yml', x: 20, y: 264, s: 'high' as Severity },
  ]
  return (
    <div className="relative grid-bg min-h-[320px]" aria-label="Configuration map preview" role="img">
      <p className="label absolute left-4 top-3">Configuration map</p>
      <svg className="absolute inset-0 h-full w-full" viewBox="0 0 300 330" preserveAspectRatio="xMidYMid meet" aria-hidden>
        <path d="M90 64 C90 84 90 84 90 104" stroke="var(--high)" strokeWidth="1.6" strokeDasharray="4 3" fill="none" />
        <path d="M90 144 C90 170 210 160 210 184" stroke="var(--medium)" strokeWidth="1.6" strokeDasharray="4 3" fill="none" />
        <path d="M90 144 C90 200 90 220 90 264" stroke="var(--high)" strokeWidth="1.6" strokeDasharray="4 3" fill="none" />
        <path d="M160 44 C250 60 250 250 160 284" stroke="var(--border-strong)" strokeWidth="1.4" fill="none" />
        {nodes.map((n) => (
          <g key={n.id}>
            <rect x={n.x} y={n.y} width="140" height="40" rx="7" fill="var(--surface)" stroke="var(--border-strong)" />
            <text x={n.x + 10} y={n.y + 24} fontSize="10.5" fontFamily="var(--font-mono)" fill="var(--text)">{n.label}</text>
            <circle cx={n.x + 128} cy={n.y + 20} r="3" fill={`var(--${n.s})`} />
          </g>
        ))}
      </svg>
    </div>
  )
}

/* ------------------------------------------------------------------ how it works */

function HowItWorks() {
  const steps = [
    { icon: <HardDrive size={15} />, title: 'Point it at a repository', body: 'Choose a local folder or upload only the configuration files. Keyweft lists what it found before reading anything.' },
    { icon: <ScanSearch size={15} />, title: 'Parse, never execute', body: 'Dotenv, Compose, Dockerfiles and CI files are parsed with hardened, size-limited parsers. No script, container or pipeline is run.' },
    { icon: <Network size={15} />, title: 'Map every variable', body: 'Each variable is traced across files: where it is declared, interpolated, passed as a build arg or provided by CI.' },
    { icon: <GitPullRequest size={15} />, title: 'Review and fix', body: 'Findings come with the evidence lines side by side. Simple fixes are offered as a diff that you approve before anything is written.' },
  ]
  return (
    <Section id="how" eyebrow="How it works" title="One scan, every place a variable lives"
      intro="Configuration is spread across files that were never designed to know about each other. Keyweft reads them together and reports where they disagree.">
      <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {steps.map((s, i) => (
          <li key={s.title}>
            <Card className="h-full p-5">
              <div className="flex items-center gap-3"><IconTile>{s.icon}</IconTile><span className="mono text-[11px] text-fg-3">0{i + 1}</span></div>
              <h3 className="mt-4 font-medium text-[15px]">{s.title}</h3>
              <p className="mt-1.5 text-[13px] leading-relaxed text-fg-2">{s.body}</p>
            </Card>
          </li>
        ))}
      </ol>
    </Section>
  )
}

/* ------------------------------------------------------------------ sources */

function Sources() {
  const sources = [
    { icon: <FileKey2 size={15} />, name: 'Dotenv files', files: '.env.example · .env.sample · .env.template · .env · .env.production', note: 'Templates are the baseline. Real .env values are classified, never stored.' },
    { icon: <Boxes size={15} />, name: 'Docker Compose', files: 'docker-compose.yml · compose.yaml · overrides', note: 'environment, env_file, build.args and every ${VAR} interpolation form.' },
    { icon: <Container size={15} />, name: 'Dockerfiles', files: 'Dockerfile · Dockerfile.* · *.dockerfile', note: 'ARG and ENV per build stage, including args that are passed but never used.' },
    { icon: <GitBranch size={15} />, name: 'GitHub Actions', files: '.github/workflows/*.yml', note: 'Workflow, job and step env, secrets.* and vars.* mappings, docker steps.' },
    { icon: <Workflow size={15} />, name: 'GitLab CI', files: '.gitlab-ci.yml', note: 'Global and job variables, scripts and Docker usage.' },
    { icon: <Code2 size={15} />, name: 'Application source (opt-in)', files: 'JS/TS · Python · Go · Ruby · PHP · Java/Kotlin and more', note: 'Finds process.env, os.getenv and similar reads so unused variables can be confirmed.' },
  ]
  return (
    <Section id="sources" eyebrow="Sources supported" title="The files your deploy actually depends on"
      intro="Kubernetes manifests, Helm charts and Terraform are not read yet. Files that are too large or unsafe to read are listed as skipped, with the reason.">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {sources.map((s) => (
          <Card key={s.name} className="p-5">
            <div className="flex items-center gap-3"><IconTile>{s.icon}</IconTile><h3 className="font-medium">{s.name}</h3></div>
            <p className="mono mt-3 text-[11.5px] leading-relaxed text-fg-3">{s.files}</p>
            <p className="mt-2 text-[13px] leading-relaxed text-fg-2">{s.note}</p>
          </Card>
        ))}
      </div>
    </Section>
  )
}

/* ------------------------------------------------------------------ drift types */

function DriftTypes() {
  const types: { name: string; s: Severity; body: string }[] = [
    { name: 'Missing', s: 'high', body: 'Declared in the template but never passed to the service that needs it.' },
    { name: 'Orphaned', s: 'high', body: 'Referenced by Compose or CI but declared nowhere, so it resolves to an empty string.' },
    { name: 'Suspected rename', s: 'medium', body: 'One name disappeared and a similar one appeared. Scored by token overlap and CI value mappings, with a confidence you can see.' },
    { name: 'Unused', s: 'low', body: 'Declared but never read. Confirmed only when application source is scanned; otherwise reported as potential.' },
    { name: 'Duplicates', s: 'medium', body: 'The same key twice in one file, or names that differ only by case.' },
    { name: 'CI inconsistencies', s: 'high', body: 'Jobs that run Docker without providing required inputs, or read env that nothing sets.' },
    { name: 'Cross-file drift', s: 'medium', body: 'Build args that no Dockerfile consumes, production files missing template variables, and similar mismatches.' },
  ]
  return (
    <Section id="drift" eyebrow="Drift types" title="Seven ways configuration quietly breaks"
      intro="Every finding names its rule, its evidence and how sure Keyweft is. Severity reflects how likely it is to break a running deploy, not how it looks.">
      <div className="grid gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-2 lg:grid-cols-3">
        {types.map((t) => (
          <div key={t.name} className="bg-surface p-5">
            <div className="flex items-center gap-2"><SevDot s={t.s} /><h3 className="font-medium">{t.name}</h3></div>
            <p className="mt-2 text-[13px] leading-relaxed text-fg-2">{t.body}</p>
          </div>
        ))}
        <div className="bg-surface p-5 sm:col-span-2 lg:col-span-2 flex items-center">
          <p className="text-[13px] leading-relaxed text-fg-2">
            <span className="text-fg font-medium">Health score.</span> 100 minus a weighted count of open findings (critical 15, high 6, medium 2, low 0.5), floored at 0. It moves when you fix things, not when you add files.
          </p>
        </div>
      </div>
    </Section>
  )
}

/* ------------------------------------------------------------------ examples */

function Examples() {
  return (
    <Section id="examples" eyebrow="Example findings" title="Evidence first, opinion second"
      intro="Each finding shows the exact lines involved in each file. These come from the demo workspace.">
      <div className="grid gap-5 xl:grid-cols-2">
        <ExampleFinding s="medium" title="Suspected rename: DATABASE_URL → DB_CONNECTION_URL" rule="renamed.suspected · confidence 91%"
          left={{ file: '.env.example', lines: [['9', 'DATABASE_URL=', true], ['10', 'REDIS_URL=redis://localhost:6379', false]] }}
          right={{ file: 'docker-compose.yml', lines: [['14', '- DB_CONNECTION_URL=${DB_CONNECTION_URL}', true], ['15', '- REDIS_URL=${REDIS_URL}', false]] }}
          why="Token overlap (DB, URL) plus CI mapping DB_CONNECTION_URL from secrets.DATABASE_URL." />
        <ExampleFinding s="high" title="JWT_SECRET is missing from Docker Compose" rule="missing.compose · deterministic"
          left={{ file: '.env.example', lines: [['14', 'JWT_SECRET=', true], ['15', 'CORS_ORIGIN=http://localhost:3000', false]] }}
          right={{ file: 'src/config.ts', lines: [['8', 'jwtSecret: required("JWT_SECRET", process.env.JWT_SECRET),', true]] }}
          why="Read by the application, documented in the template, never passed to the api service." />
      </div>
    </Section>
  )
}

type Pane = { file: string; lines: [string, string, boolean][] }

function ExampleFinding({ s, title, rule, left, right, why }: { s: Severity; title: string; rule: string; left: Pane; right: Pane; why: string }) {
  return (
    <Card className="overflow-hidden">
      <div className="border-b border-line p-4">
        <SevBadge s={s} />
        <h3 className="mt-2 font-medium">{title}</h3>
        <p className="mono mt-0.5 text-[11px] text-fg-3">{rule}</p>
      </div>
      <div className="grid sm:grid-cols-2 divide-y sm:divide-y-0 sm:divide-x divide-line">
        {[left, right].map((p) => (
          <div key={p.file} className="min-w-0">
            <p className="mono border-b border-line px-3 py-1.5 text-[11px] text-fg-3">{p.file}</p>
            <div className="mono py-1 text-[11.5px] leading-[1.8]">
              {p.lines.map(([n, t, hl]) => (
                <div key={n} className={cx('flex gap-3 px-3 whitespace-pre', hl && 'bg-[var(--hl)]')}>
                  <span className="w-5 shrink-0 text-right text-fg-3">{n}</span><span className="truncate">{t}</span>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
      <p className="border-t border-line px-4 py-3 text-[12.5px] text-fg-2">{why}</p>
    </Card>
  )
}

/* ------------------------------------------------------------------ CI/CD */

function CiCd() {
  const codes = [['0', 'Passed, or no policy configured'], ['1', 'Findings at or above --fail-on (or parse errors with --strict)'], ['2', 'Usage or configuration error']]
  return (
    <Section id="ci" eyebrow="CI/CD" title="The same engine in every pull request"
      intro="The CLI runs the exact rules the app uses. It never fails a build unless you set a policy, and its JSON output is redacted like everything else.">
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
        <div className="min-w-0 space-y-5">
          <CodeBlock title="Terminal" code={`${INSTALL}\nkeyweft scan . --fail-on high`} />
          <Card className="p-5">
            <p className="label">Exit codes</p>
            <dl className="mt-3 space-y-2 text-[13px]">
              {codes.map(([c, d]) => (
                <div key={c} className="flex gap-3"><dt className="mono w-4 text-accent">{c}</dt><dd className="text-fg-2">{d}</dd></div>
              ))}
            </dl>
            <p className="mt-4 text-[12px] text-fg-3">Commit a <span className="mono">.keyweft.yml</span> to share thresholds and reviewed exclusions with your team.</p>
          </Card>
        </div>
        <CodeBlock title=".github/workflows/keyweft.yml" code={GHA} />
      </div>
      <p className="mt-4 text-[12px] text-fg-3">Keyweft is not on PyPI yet, so these commands install it from its GitHub repository.</p>
    </Section>
  )
}

/* ------------------------------------------------------------------ security */

function Security() {
  const points = [
    { icon: <HardDrive size={15} />, title: 'Local-first', body: 'The API binds to 127.0.0.1 and rejects other hosts and cross-site requests. No telemetry, no accounts, no outbound calls.' },
    { icon: <ScanSearch size={15} />, title: 'Static analysis only', body: 'Nothing from a scanned repository is executed: no scripts, containers, pipelines or package installs.' },
    { icon: <Lock size={15} />, title: 'Values are not stored', body: 'Values are classified (empty, placeholder, set, secret-like) and discarded. Findings, logs and exports pass through one redaction service.' },
    { icon: <ShieldCheck size={15} />, title: 'Hardened parsers', body: 'Size, depth, alias and file-count limits. YAML is composed safely, never constructed into objects. Symlinks cannot escape the project.' },
    { icon: <Check size={15} />, title: 'Approval before any write', body: 'Fixes are shown as a diff and need explicit approval. A hash check refuses to write if the file changed since the preview.' },
    { icon: <Undo2 size={15} />, title: 'Backups and undo', body: 'Every applied change keeps a private backup outside the project and can be undone. No real secret value is ever invented.' },
  ]
  return (
    <Section id="security" eyebrow="Security & privacy" title="Built for files that hold your secrets"
      intro="Configuration files are among the most sensitive files in a repository. Keyweft is designed so that reading them is the only thing it does unless you approve otherwise.">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {points.map((p) => (
          <Card key={p.title} className="p-5">
            <div className="flex items-center gap-3"><IconTile>{p.icon}</IconTile><h3 className="font-medium">{p.title}</h3></div>
            <p className="mt-3 text-[13px] leading-relaxed text-fg-2">{p.body}</p>
          </Card>
        ))}
      </div>
      <p className="mt-5 text-[12px] text-fg-3">
        Keyweft has not had an independent security audit and holds no certifications. The threat model and its known limits are published with the source.
      </p>
    </Section>
  )
}

/* ------------------------------------------------------------------ workflow */

function WorkflowSection() {
  const stages = [
    { icon: <Terminal size={15} />, when: 'While you code', body: 'Run keyweft scan before committing a new variable, or keep the app open and rescan with one click.' },
    { icon: <GitPullRequest size={15} />, when: 'In the pull request', body: 'CI fails on high-severity drift, so a renamed variable cannot reach main without its Compose and CI counterparts.' },
    { icon: <Network size={15} />, when: 'Before a release', body: 'Open the configuration map to see which files still disagree, and the scan history to see whether health is improving.' },
    { icon: <Check size={15} />, when: 'When something is intentional', body: 'Ignore a finding with a reason and scope. Exclusions are visible, counted and can be committed in .keyweft.yml.' },
  ]
  return (
    <Section id="workflow" eyebrow="Developer workflow" title="Fits the loop you already have">
      <ol className="relative grid gap-6 md:grid-cols-4">
        <span className="absolute left-0 right-0 top-4 hidden h-px bg-line md:block" aria-hidden />
        {stages.map((s) => (
          <li key={s.when} className="relative">
            <span className="relative grid size-8 place-items-center rounded-full border border-line-strong bg-bg text-accent">{s.icon}</span>
            <h3 className="mt-4 font-medium">{s.when}</h3>
            <p className="mt-1.5 text-[13px] leading-relaxed text-fg-2">{s.body}</p>
          </li>
        ))}
      </ol>
    </Section>
  )
}

/* ------------------------------------------------------------------ FAQ */

const FAQ: [string, ReactNode][] = [
  ['Does Keyweft upload my configuration anywhere?', 'No. Scans run on your machine against a local API bound to 127.0.0.1. There is no telemetry and no external AI service. Uploaded files are copied into a private local data folder and can be deleted from Settings.'],
  ['Does it read my real secret values?', 'It has to read .env files to know which variables are set, but values are only classified (empty, placeholder, set or secret-like) and then dropped. They are not written to the database, logs or exports, and file views of real .env files are fully masked.'],
  ['Will it change my files?', 'Only when you approve a specific diff. Fixes are limited to adding one line (a Compose environment entry or an empty template entry), a backup is stored first, and the change can be undone.'],
  ['How accurate are suspected renames?', 'They are heuristics and labelled as such, with a confidence score built from name similarity and evidence such as CI mapping DB_CONNECTION_URL from secrets.DATABASE_URL. Review them before acting; ignore them with a reason when they are wrong.'],
  ['What if my project uses Kubernetes, Helm or Terraform?', 'Those are not supported yet. Keyweft will still analyse the dotenv, Compose, Dockerfile and CI files it understands and ignores the rest, so variables set only in those files can show up as orphaned. Exclude those findings with a reason.'],
  ['Can I use it without the web app?', <>Yes. <span className="mono text-[12.5px]">keyweft scan PATH</span> prints text or JSON and exits non-zero only when a policy you set is breached.</>],
]

function Faq() {
  const [open, setOpen] = useState<number | null>(0)
  return (
    <Section id="faq" eyebrow="FAQ" title="Questions developers ask first">
      <div className="max-w-3xl divide-y divide-line rounded-lg border border-line bg-surface">
        {FAQ.map(([q, a], i) => (
          <div key={q}>
            <h3>
              <button className="flex w-full items-center gap-3 px-5 py-4 text-left font-medium hover:text-fg" aria-expanded={open === i} aria-controls={`faq-${i}`} onClick={() => setOpen(open === i ? null : i)}>
                <span className="flex-1">{q}</span>
                <ChevronDown size={15} className={cx('shrink-0 text-fg-3 transition-transform', open === i && 'rotate-180')} />
              </button>
            </h3>
            <div id={`faq-${i}`} hidden={open !== i} className="px-5 pb-4 -mt-1 text-[13.5px] leading-relaxed text-fg-2">{a}</div>
          </div>
        ))}
      </div>
    </Section>
  )
}

/* ------------------------------------------------------------------ final CTA + footer */

function FinalCta() {
  return (
    <section className="border-t border-line">
      <div className="mx-auto max-w-6xl px-5 py-20">
        <div className="relative overflow-hidden rounded-xl border border-line-strong bg-surface px-6 py-12 md:px-12 text-center">
          <div className="grid-bg absolute inset-0 opacity-70 [mask-image:radial-gradient(ellipse_at_center,black,transparent_70%)]" aria-hidden />
          <div className="relative">
            <Mark size={36} className="mx-auto" />
            <h2 className="mt-5 text-[26px] md:text-[32px] font-semibold tracking-[-0.02em]">Find the drift before your deploy does.</h2>
            <p className="mx-auto mt-3 max-w-xl text-fg-2">Start with the demo workspace in under a minute, then point Keyweft at your own repository.</p>
            <div className="mt-7 flex flex-wrap justify-center gap-3">
              <Link to="/welcome" className="inline-flex h-10 items-center gap-1.5 rounded-md bg-accent px-5 font-medium text-accent-ink hover:brightness-110">Analyze a project <ArrowRight size={15} /></Link>
              <a href="#how" className="inline-flex h-10 items-center rounded-md border border-line-strong bg-bg px-5 hover:bg-surface-2">See how it works</a>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}

function Footer() {
  return (
    <footer className="border-t border-line">
      <div className="mx-auto flex max-w-6xl flex-col gap-6 px-5 py-10 md:flex-row md:items-start">
        <div className="max-w-xs">
          <Wordmark />
          <p className="mt-3 text-[13px] text-fg-2">Every variable. Every config. One consistent system.</p>
        </div>
        <nav aria-label="Footer" className="grid grid-cols-2 gap-x-12 gap-y-2 text-[13px] text-fg-2 md:ml-auto sm:grid-cols-3">
          <a href="#how" className="hover:text-fg">How it works</a>
          <a href="#sources" className="hover:text-fg">Sources</a>
          <a href="#drift" className="hover:text-fg">Drift types</a>
          <a href="#ci" className="hover:text-fg">CI/CD</a>
          <a href="#security" className="hover:text-fg">Security</a>
          <a href="#faq" className="hover:text-fg">FAQ</a>
          <Link to="/app" className="hover:text-fg">Open app</Link>
          <Link to="/welcome" className="hover:text-fg">Demo workspace</Link>
        </nav>
      </div>
      <div className="mx-auto max-w-6xl px-5 pb-8 text-[12px] text-fg-3">Keyweft 0.1.0 · runs locally · no telemetry</div>
    </footer>
  )
}
