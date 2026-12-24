import { useEffect, useMemo, useRef, useState } from 'react'
import { Camera, ChevronDown, Crosshair, Hexagon, MapPin, MousePointer2, MoveVertical, Ruler, Box, Columns2, Map as MapIcon } from 'lucide-react'
import { MODE_LABEL, Tool, ViewMode, useApp } from '../../store/useApp'
import { Viewer2D } from '../viewer/Viewer2D'
import { Viewer3D } from '../viewer/Viewer3D'
import { AskPanel, GcpDialog, GcpPanel, InspectPanel, LayersPanel, MeasurePanel, SunPanel, TerrainPanel } from '../panels/panels'
import { Btn, Badge, Empty, Segmented, cx } from '../ui'
import { captureRegistry, download } from '../../lib/flight'
import { buildingAt, fmt, fmtLat, fmtLon, sampleGrid, slopeAt, xyToLonLat } from '../../lib/geo'
import { NoScene } from './Dashboard'

const TOOLS: { id: Tool; label: string; icon: any }[] = [
  { id: 'select', label: 'Select', icon: MousePointer2 }, { id: 'point', label: 'Point', icon: MapPin }, { id: 'distance', label: 'Distance', icon: Ruler },
  { id: 'area', label: 'Area', icon: Hexagon }, { id: 'height', label: 'Height', icon: MoveVertical }, { id: 'gcp', label: 'GCP', icon: Crosshair },
]
const MODES: ViewMode[] = ['rgb', 'depth', 'elevation', 'dsm', 'slope', 'contours', 'hillshade', 'confidence', 'buildings']
const TABS = [['inspect', 'Inspect'], ['measure', 'Measure'], ['layers', 'Layers'], ['terrain', 'Terrain'], ['sun', 'Sun'], ['gcp', 'GCP'], ['ask', 'Ask']]

function ZoomMenu() {
  const s = useApp(); const [open, setOpen] = useState(false); const ref = useRef<HTMLDivElement>(null)
  useEffect(() => { const h = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false) }; window.addEventListener('mousedown', h); return () => window.removeEventListener('mousedown', h) }, [])
  const items: [string, () => void, boolean][] = [
    ['Zoom to scene', () => s.focus('scene'), true], ['Zoom to selection', () => s.focus('selection'), !!s.selection.point], ['Zoom to building', () => s.focus('building'), !!s.selection.buildingId], ['Reset view', () => s.focus('reset'), true],
    ...s.scene!.regions.map((r): [string, () => void, boolean] => [`Region: ${r.name}`, () => s.focus('region', { bbox: r.bbox }), true]),
  ]
  return (
    <div className="relative" ref={ref}>
      <Btn size="sm" onClick={() => setOpen(!open)}>Zoom <ChevronDown size={12} /></Btn>
      {open && <div className="absolute z-30 mt-1 right-0 w-56 bg-ink-panel border border-ink-line rounded shadow-xl py-1">{items.map(([l, f, en]) => <button key={l} disabled={!en} onClick={() => { f(); setOpen(false) }} className="w-full text-left px-3 py-1.5 text-sm hover:bg-ink-raised disabled:opacity-40">{l}</button>)}
        <div className="border-t border-ink-line mt-1 pt-1 px-3 py-1 text-[11px] text-fg-faint">More (coordinates, by building) in the Terrain tab.</div></div>}
    </div>
  )
}

function StatusBar() {
  const s = useApp(); const { hover, dem, scene, selection, buildings } = s; if (!scene || !dem) return null
  const h = hover ? { ll: xyToLonLat(scene, hover.x, hover.y), el: sampleGrid(dem, hover.x, hover.y), sl: slopeAt(dem, hover.x, hover.y), b: buildingAt(buildings, hover.x, hover.y) } : null
  const cal = scene.calibration
  return (
    <div className="h-7 shrink-0 border-t border-ink-line bg-ink-panel flex items-center gap-4 px-3 text-xs text-fg-muted num overflow-hidden whitespace-nowrap">
      <span className="text-fg w-[300px] truncate">{h ? `${fmtLat(h.ll[1])}  ${fmtLon(h.ll[0])}` : 'Move over the map for coordinates'}</span>
      <span className="w-24">{h ? `Elev ${fmt(h.el)} m` : ''}</span><span className="w-24">{h ? `Slope ${fmt(h.sl)}°` : ''}</span><span className="w-20 text-amber">{h?.b ? h.b.id : ''}</span>
      <span className="ml-auto flex items-center gap-3"><span>{scene.crs.split(' ')[0]}</span><span>Mode: {scene.processing?.mode ?? '-'}</span>
        <span className={cal.status === 'calibrated' ? 'text-ok' : cal.status === 'poor_fit' ? 'text-bad' : 'text-warn'}>Cal: {cal.status.replace(/_/g, ' ')}</span>{scene.is_synthetic && <Badge tone="amber">synthetic</Badge>}</span>
    </div>
  )
}

export function Workspace() {
  const s = useApp(); const { scene, layout, tool } = s
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement; if (/INPUT|TEXTAREA|SELECT/.test(t.tagName)) return
      if (e.key === 'Escape') { s.cancelDraft(); if (s.tool !== 'select') s.setTool('select') }
      if (e.key === 'Enter' && s.tool === 'area') s.finishArea()
    }
    window.addEventListener('keydown', h); return () => window.removeEventListener('keydown', h)
  }, []) // eslint-disable-line
  // sun player
  useEffect(() => {
    if (!s.sun.playing) return
    const id = setInterval(() => { const st = useApp.getState(); let m = st.sun.minutes + 0.9; if (m > 1080) m = 360; st.patchSun({ minutes: m }) }, 50)
    return () => clearInterval(id)
  }, [s.sun.playing]) // eslint-disable-line
  // capture requests coming from the Export page
  useEffect(() => {
    if (!s.pendingCapture || !scene) return
    const which = s.pendingCapture
    const t = setTimeout(async () => {
      try {
        const fn = captureRegistry[which]; if (!fn) throw new Error(`The ${which.toUpperCase()} view is not visible`)
        download(await fn(), `depthwizard_${scene.id}_${which}_view.png`); s.notify('Screenshot saved', 'ok')
      } catch (e: any) { s.notify(e.message, 'error') } finally { s.set({ pendingCapture: null }) }
    }, 1200)
    return () => clearTimeout(t)
  }, [s.pendingCapture, scene]) // eslint-disable-line
  const shot = async () => {
    try { for (const k of ['2d', '3d'] as const) { const fn = captureRegistry[k]; if (fn) download(await fn(), `depthwizard_${scene!.id}_${k}_view.png`) } s.notify('Screenshot saved', 'ok') } catch (e: any) { s.notify('Screenshot failed: ' + e.message, 'error') }
  }
  const tab = s.rightTab
  const panel = useMemo(() => ({ inspect: <InspectPanel />, measure: <MeasurePanel />, layers: <LayersPanel />, terrain: <TerrainPanel />, sun: <SunPanel />, gcp: <GcpPanel />, ask: <AskPanel /> } as Record<string, JSX.Element>)[tab], [tab]) // eslint-disable-line
  if (!scene) return <NoScene />
  return (
    <div className="h-full flex flex-col min-w-0">
      <div className="shrink-0 flex flex-wrap items-center gap-x-3 gap-y-1.5 px-3 py-2 border-b border-ink-line bg-ink-panel">
        <Segmented size="sm" value={layout} onChange={(v) => s.set({ layout: v })} options={[{ value: '2d', label: <span className="flex items-center gap-1"><MapIcon size={13} />2D</span> }, { value: 'split', label: <span className="flex items-center gap-1"><Columns2 size={13} />Split</span> }, { value: '3d', label: <span className="flex items-center gap-1"><Box size={13} />3D</span> }]} />
        <div className="flex items-center gap-1 overflow-x-auto max-w-full" role="tablist" aria-label="Visualization mode">
          {MODES.map((m) => <button key={m} role="tab" aria-selected={s.viewMode === m && !s.viewImage} onClick={() => s.setViewMode(m)} className={cx('px-2 py-1 text-xs rounded border whitespace-nowrap', s.viewMode === m && !s.viewImage ? 'border-steel bg-steel/20 text-steel-strong' : 'border-transparent text-fg-muted hover:bg-ink-raised hover:text-fg')}>{MODE_LABEL[m]}</button>)}
          <button onClick={() => { s.set({ layout: '3d', viewMode: 'rgb', viewImage: null }); s.patchTerrain({ texture: 'auto' }) }} className={cx('px-2 py-1 text-xs rounded border whitespace-nowrap flex items-center gap-1', layout === '3d' && s.viewMode === 'rgb' ? 'border-steel bg-steel/20 text-steel-strong' : 'border-transparent text-fg-muted hover:bg-ink-raised hover:text-fg')}><Box size={12} />3D Terrain</button>
        </div>
        <div className="flex items-center gap-1 ml-auto">
          {TOOLS.map((t) => { const I = t.icon; return <button key={t.id} title={t.label} aria-pressed={tool === t.id} onClick={() => { s.setTool(t.id); if (t.id === 'gcp') s.set({ rightTab: 'gcp' }); else if (t.id !== 'select') s.set({ rightTab: 'measure' }) }} className={cx('h-7 px-2 flex items-center gap-1 text-xs rounded border', tool === t.id ? 'border-amber bg-amber/15 text-amber' : 'border-ink-line text-fg-muted hover:bg-ink-raised hover:text-fg')}><I size={13} />{t.label}</button> })}
          <span className="w-px h-5 bg-ink-line mx-1" /><ZoomMenu /><Btn size="sm" onClick={shot} title="Save a screenshot of the visible view(s)"><Camera size={13} />Screenshot</Btn>
        </div>
      </div>
      <div className="flex-1 min-h-0 flex">
        <div className="flex-1 min-w-0 flex">
          {layout !== '3d' && <Viewer2D className={cx('min-w-0', layout === 'split' ? 'w-1/2 border-r border-ink-line' : 'w-full')} />}
          {layout !== '2d' && <Viewer3D className={cx('min-w-0', layout === 'split' ? 'w-1/2' : 'w-full')} />}
        </div>
        <aside className="w-[340px] shrink-0 border-l border-ink-line bg-ink-panel flex flex-col min-h-0">
          <div className="flex border-b border-ink-line overflow-x-auto">{TABS.map(([id, label]) => <button key={id} onClick={() => s.set({ rightTab: id })} className={cx('px-3 py-2 text-xs h-cond uppercase tracking-wide whitespace-nowrap border-b-2', tab === id ? 'border-steel text-fg' : 'border-transparent text-fg-muted hover:text-fg')}>{label}</button>)}</div>
          <div className="flex-1 overflow-y-auto p-3.5">{panel}</div>
        </aside>
      </div>
      <StatusBar />
      <GcpDialog />
    </div>
  )
}
