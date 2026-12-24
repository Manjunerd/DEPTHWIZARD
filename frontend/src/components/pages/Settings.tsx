import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import { useApp } from '../../store/useApp'
import { Badge, Btn, Card, Row, Segmented, Toggle } from '../ui'

export function SettingsPage() {
  const s = useApp(); const st = s.settings; const [h, setH] = useState<any>(null)
  useEffect(() => { api.health().then(setH).catch(() => setH(null)) }, [])
  return (
    <div className="h-full overflow-auto p-5 space-y-4 max-w-3xl">
      <h1 className="h-cond text-2xl font-semibold">Settings</h1>
      <Card title="Display">
        <div className="space-y-3">
          <div className="flex items-center justify-between text-sm"><span>Coordinate format</span><Segmented value={st.coordFormat} onChange={(v) => s.saveSettings({ coordFormat: v })} options={[{ value: 'dd', label: 'Decimal degrees' }, { value: 'dms', label: 'Deg-min-sec' }]} /></div>
          <div className="flex items-center justify-between text-sm"><span>Default layout</span><Segmented value={st.defaultLayout} onChange={(v) => { s.saveSettings({ defaultLayout: v }); s.set({ layout: v }) }} options={[{ value: '2d', label: '2D' }, { value: 'split', label: 'Split' }, { value: '3d', label: '3D' }]} /></div>
          <div className="flex items-center justify-between text-sm"><span>Default vertical exaggeration <span className="text-amber text-xs">(visualization only)</span></span><Segmented value={st.defaultExag} onChange={(v) => { s.saveSettings({ defaultExag: v }); s.patchTerrain({ exag: v }) }} options={[0.5, 1, 2, 5].map((v) => ({ value: v, label: `${v}x` }))} /></div>
          <div className="flex items-center justify-between text-sm"><span>Default mesh resolution</span><Segmented value={st.defaultMeshRes} onChange={(v) => { s.saveSettings({ defaultMeshRes: v }); s.patchTerrain({ meshRes: v }) }} options={[{ value: 128, label: 'Low' }, { value: 256, label: 'Medium' }, { value: 512, label: 'High' }]} /></div>
          <Toggle label="Reduce motion (respects the OS setting automatically)" checked={st.reduceMotion} onChange={(v) => { s.saveSettings({ reduceMotion: v }); document.documentElement.style.scrollBehavior = v ? 'auto' : '' }} />
          <div className="flex items-center justify-between text-sm text-fg-muted"><span>Light theme</span><Badge>Coming soon</Badge></div>
          <div className="flex items-center justify-between text-sm text-fg-muted"><span>Imperial units</span><Badge>Coming soon</Badge></div>
        </div>
      </Card>
      <Card title="Backend">
        {h ? <><Row k="Status" v={<span className="text-ok">online</span>} /><Row k="API version" v={h.version} /><Row k="Depth backend" v={h.config.depth_backend} /><Row k="News provider" v={h.config.news_provider} /><Row k="Assistant" v={h.config.assistant_backend} /><Row k="Projects" v={h.projects} /></> : <div className="text-bad text-sm">Backend not reachable.</div>}
        <div className="text-xs text-fg-faint mt-2">Providers are switched in the backend <code>.env</code> file. See the README section “Replacing dummy components”.</div>
      </Card>
      <Card title="Data">
        <div className="text-sm text-fg-muted mb-3">Reset removes GCPs you added, saved measurements and calibration changes for the loaded project, restoring the shipped state.</div>
        <Btn variant="danger" disabled={!s.projectId} onClick={async () => { if (!s.projectId) return; await api.resetProject(s.projectId); await s.loadProject(s.projectId); s.notify('Project state reset', 'ok') }}>Reset loaded project state</Btn>
      </Card>
      <Card title="About"><div className="text-sm text-fg-muted space-y-1"><p>DepthWizard prototype · SIH26175 (ISRO) · Single-view height estimation and 3D flythrough.</p><p>The demo scene, its imagery, news and accuracy metrics are synthetic. The height estimator for uploads is a heuristic, not a trained model.</p></div></Card>
    </div>
  )
}
