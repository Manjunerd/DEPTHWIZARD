import { useState } from 'react'
import { Camera, Download, FileText, Printer } from 'lucide-react'
import { api } from '../../api/client'
import { useApp } from '../../store/useApp'
import { Btn, Card, Segmented, Spinner } from '../ui'
import { NoScene } from './Dashboard'

const GROUPS: { title: string; items: { id: string; label: string; desc: string }[] }[] = [
  { title: 'Images', items: [{ id: 'depth_png', label: 'Depth map', desc: 'Relative depth (PNG)' }, { id: 'elevation_png', label: 'Elevation map', desc: 'Hypsometric elevation (PNG)' }, { id: 'slope_png', label: 'Slope map', desc: 'Slope classes (PNG)' }, { id: 'dsm_png', label: 'DSM visualisation', desc: 'Shaded surface model (PNG)' }, { id: 'hillshade_png', label: 'Hillshade', desc: 'Relief shading (PNG)' }, { id: 'confidence_png', label: 'Confidence map', desc: 'Per-pixel confidence (PNG)' }] },
  { title: 'Geospatial', items: [{ id: 'geojson', label: 'All vector layers', desc: 'Buildings, roads, contours, measurements, GCPs (GeoJSON)' }, { id: 'buildings_geojson', label: 'Buildings', desc: 'Footprints with heights (GeoJSON)' }, { id: 'measurements_geojson', label: 'Measurements', desc: 'Saved measurements (GeoJSON)' }, { id: 'dsm_tif', label: 'DSM', desc: 'Calibrated surface model (GeoTIFF, EPSG:4326)' }, { id: 'dem_tif', label: 'DEM', desc: 'Calibrated bare earth (GeoTIFF, EPSG:4326)' }] },
  { title: '3D', items: [{ id: 'glb', label: '3D scene (GLB)', desc: 'Textured terrain + building extrusions, real-world scale' }, { id: 'obj', label: 'Terrain (OBJ)', desc: 'Geometry with vertex colours' }] },
]

export function ExportPage() {
  const s = useApp(); const [interval, setIv] = useState<5 | 10 | 20>(10); const [report, setReport] = useState<string | null>(null); const [busy, setBusy] = useState(false)
  if (!s.scene || !s.projectId) return <NoScene />
  const pid = s.projectId
  const genReport = async () => { setBusy(true); try { setReport(await (await fetch(api.exportUrl(pid, 'report_html'))).text()) } catch (e: any) { s.notify(e.message, 'error') } finally { setBusy(false) } }
  const shot = (which: '2d' | '3d') => { s.set({ page: 'workspace', layout: which, pendingCapture: which }); s.notify('Opening the viewer to capture a screenshot…') }
  return (
    <div className="h-full overflow-auto p-5 space-y-4 max-w-5xl">
      <h1 className="h-cond text-2xl font-semibold">Export</h1>
      {s.scene.is_synthetic && <div className="text-sm text-amber border border-amber/40 bg-amber/5 rounded px-3 py-2">Exports of the demo scene contain synthetic data and are labelled as such.</div>}
      {GROUPS.map((g) => (
        <Card key={g.title} title={g.title}><div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2.5">{g.items.map((i) => (
          <div key={i.id} className="border border-ink-line rounded p-2.5 flex flex-col gap-1.5"><div className="text-sm font-medium">{i.label}</div><div className="text-xs text-fg-muted flex-1">{i.desc}</div>
            <a href={api.exportUrl(pid, i.id, interval)} download><Btn size="sm" className="w-full"><Download size={12} />Download</Btn></a></div>))}
          {g.title === 'Geospatial' && <div className="border border-ink-line rounded p-2.5 flex flex-col gap-1.5"><div className="text-sm font-medium">Contours</div><div className="text-xs text-fg-muted">GeoJSON at the chosen interval</div><Segmented size="sm" value={interval} onChange={setIv} options={[5, 10, 20].map((v) => ({ value: v as 5 | 10 | 20, label: `${v} m` }))} /><a href={api.exportUrl(pid, 'contours_geojson', interval)} download><Btn size="sm" className="w-full"><Download size={12} />Download</Btn></a></div>}
          {g.title === 'Images' && <><div className="border border-ink-line rounded p-2.5 flex flex-col gap-1.5"><div className="text-sm font-medium">Screenshot · 3D view</div><div className="text-xs text-fg-muted flex-1">Current camera, lighting and layers</div><Btn size="sm" onClick={() => shot('3d')}><Camera size={12} />Capture</Btn></div>
            <div className="border border-ink-line rounded p-2.5 flex flex-col gap-1.5"><div className="text-sm font-medium">Screenshot · 2D view</div><div className="text-xs text-fg-muted flex-1">Current layer with overlays</div><Btn size="sm" onClick={() => shot('2d')}><Camera size={12} />Capture</Btn></div></>}
        </div></Card>))}
      <Card title="Analysis report" right={report && <div className="flex gap-1.5"><Btn size="sm" onClick={() => { const w = document.querySelector<HTMLIFrameElement>('#report-frame')?.contentWindow; w?.focus(); w?.print() }}><Printer size={12} />Print / save PDF</Btn><a href={api.exportUrl(pid, 'report_html')} download><Btn size="sm"><Download size={12} />HTML</Btn></a><a href={api.exportUrl(pid, 'report_md')} download><Btn size="sm"><Download size={12} />Markdown</Btn></a></div>}>
        <p className="text-sm text-fg-muted mb-3">Scene, input, processing mode, elevation and slope statistics, buildings, measurements, accuracy, GCPs and warnings.</p>
        {!report ? <Btn variant="primary" onClick={genReport} disabled={busy}>{busy ? <Spinner /> : <FileText size={14} />}Generate report</Btn> : <iframe id="report-frame" title="Report preview" srcDoc={report} className="w-full h-[560px] rounded border border-ink-line bg-white" />}
      </Card>
    </div>
  )
}
