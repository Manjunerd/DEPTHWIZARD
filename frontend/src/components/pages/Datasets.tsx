import { useEffect, useState } from 'react'
import { Database, ExternalLink, FilePlus2, Trash2 } from 'lucide-react'
import { api, url } from '../../api/client'
import { useApp } from '../../store/useApp'
import { Badge, Btn, Card, DemoBadge, Spinner } from '../ui'

export function Datasets() {
  const s = useApp(); const [ds, setDs] = useState<any>(null); const [busy, setBusy] = useState<string | null>(null)
  useEffect(() => { api.datasets().then(setDs).catch((e) => s.notify(e.message, 'error')); s.refreshProjects() }, []) // eslint-disable-line
  const gamus = ds?.datasets?.find((d: any) => d.id === 'gamus')
  const load = async (id: string) => { setBusy(id); try { const p = await api.loadGamus(id); await s.loadProject(p.id); s.set({ page: 'workspace' }) } catch (e: any) { s.notify(e.message, 'error') } finally { setBusy(null) } }
  return (
    <div className="h-full overflow-auto p-5 space-y-4 max-w-5xl">
      <div className="flex items-center justify-between"><div><h1 className="h-cond text-2xl font-semibold">Dataset manager</h1><p className="text-sm text-fg-muted">Scenes, uploads and dataset adapters.</p></div><Btn variant="primary" onClick={() => s.set({ newAnalysisOpen: true })}><FilePlus2 size={14} />Import imagery</Btn></div>
      <Card title="Projects">
        <div className="divide-y divide-ink-soft">{s.projects.map((p) => (
          <div key={p.id} className="flex items-center gap-3 py-2">
            <div className="w-14 h-14 rounded border border-ink-line bg-ink overflow-hidden shrink-0">{p.files[0] && <img src={url(p.files[0].preview_url)} alt="" className="w-full h-full object-cover" onError={(e) => ((e.target as HTMLImageElement).style.display = 'none')} />}</div>
            <div className="flex-1 min-w-0"><div className="font-medium truncate">{p.name}</div><div className="text-xs text-fg-muted">{p.source} · {p.status} · {p.mode ?? 'not processed'}{p.files.length ? ` · ${p.files.length} file(s)` : ''}</div></div>
            {p.id === 'demo' && <DemoBadge label="built-in" />}{p.id === s.projectId && <Badge tone="steel">loaded</Badge>}
            {p.status === 'ready' && <Btn size="sm" onClick={async () => { await s.loadProject(p.id); s.go('workspace') }}>Open</Btn>}
            {p.status === 'uploaded' && <Btn size="sm" onClick={() => s.startProcessing(p.id, 'estimate')}>Process</Btn>}
            {p.id !== 'demo' && <button aria-label="Delete project" className="text-fg-faint hover:text-bad" onClick={async () => { await api.deleteProject(p.id); if (s.projectId === p.id) s.set({ scene: null, projectId: null }); s.refreshProjects() }}><Trash2 size={15} /></button>}
          </div>))}</div>
      </Card>
      <Card title="GAMUS dataset adapter" right={<a className="text-xs text-steel hover:underline inline-flex items-center gap-1" href="https://huggingface.co/datasets/earthflow/GAMUS" target="_blank" rel="noreferrer">Hugging Face <ExternalLink size={11} /></a>}>
        {!gamus ? <Spinner /> : (
          <div className="space-y-3">
            <div className="flex flex-wrap gap-2 items-center">{gamus.using_demo_sample ? <DemoBadge label="GAMUS-style synthetic sample" /> : <Badge tone="ok">local GAMUS data</Badge>}<span className="text-sm text-fg-muted">{gamus.sample_count} tile(s) found · GSD {gamus.gsd_m} m/px</span></div>
            <p className="text-sm text-fg-muted">{gamus.note} The adapter reads RGB and height tiles from <code className="bg-ink-raised px-1 rounded">{gamus.expected_layout.rgb}/</code>, <code className="bg-ink-raised px-1 rounded">{gamus.expected_layout.height}/</code> and optional <code className="bg-ink-raised px-1 rounded">{gamus.expected_layout.labels}/</code>, and converts each tile into a project (buildings are derived from the height layer).</p>
            <div className="grid sm:grid-cols-3 gap-2">{gamus.samples.map((t: string) => <div key={t} className="border border-ink-line rounded p-2 flex items-center justify-between"><span className="text-sm">{t}</span><Btn size="sm" disabled={busy === t} onClick={() => load(t)}>{busy === t ? <Spinner size={12} /> : <Database size={12} />}Load</Btn></div>)}</div>
            <div className="text-xs text-fg-faint border-t border-ink-soft pt-2">To use the real dataset, download it from Hugging Face, then set <code>GAMUS_DIR</code> (and folder names if they differ) in <code>.env</code> and restart the backend. Steps are in the README.</div>
          </div>)}
      </Card>
    </div>
  )
}
