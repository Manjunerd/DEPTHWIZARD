import { useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, Crosshair, Info, Pause, Play, Sparkles, Trash2 } from 'lucide-react'
import { api } from '../../api/client'
import { url } from '../../api/client'
import { MODE_LABEL, ViewMode, useApp } from '../../store/useApp'
import { fmt, fmtArea, fmtInt, fmtLat, fmtLen, fmtLon, xyToLonLat, lonLatToXY } from '../../lib/geo'
import { hhmm, sunAt } from '../../lib/sun'
import { Badge, Btn, Row, Segmented, Slider, Toggle, cx, Spinner, LegendBar, Modal } from '../ui'

const H = ({ children }: { children: React.ReactNode }) => <div className="h-cond text-[11px] uppercase tracking-wider text-fg-faint mt-4 mb-1.5 first:mt-0">{children}</div>

export function InspectPanel() {
  const s = useApp(); const { selection, buildings, scene } = s; const info = selection.info
  const b = buildings.find((q) => q.id === selection.buildingId)
  if (!selection.point) return <div className="text-sm text-fg-muted space-y-2"><p>Click the map or terrain to inspect a location, or click a building to estimate its height.</p><p className="text-fg-faint">Tip: the Select tool is active by default. Selection is shared between the 2D and 3D views.</p></div>
  return (
    <div>
      {b && (
        <div className="border border-amber/50 bg-amber/5 rounded p-3 mb-3">
          <div className="flex items-center justify-between"><div className="h-cond text-base font-semibold text-amber">BUILDING {b.id}</div><Badge>{b.type}</Badge></div>
          <div className="grid grid-cols-2 gap-x-4 gap-y-2 mt-2">
            <div><div className="text-[11px] text-fg-faint uppercase h-cond">Height</div><div className="text-2xl font-semibold num">{fmt(b.height)} <span className="text-sm font-normal text-fg-muted">m</span></div></div>
            <div><div className="text-[11px] text-fg-faint uppercase h-cond">Confidence</div><div className="text-2xl font-semibold num">{fmt(b.confidence * 100, 0)}<span className="text-sm font-normal text-fg-muted">%</span></div></div>
            <div><div className="text-[11px] text-fg-faint uppercase h-cond">Ground</div><div className="num">{fmt(b.ground_elevation)} m</div></div>
            <div><div className="text-[11px] text-fg-faint uppercase h-cond">Roof</div><div className="num">{fmt(b.roof_elevation)} m</div></div>
            <div className="col-span-2"><div className="text-[11px] text-fg-faint uppercase h-cond">Footprint</div><div className="num">{fmtInt(b.area)} m²{b.built_year ? ` · built ~${b.built_year}` : ''}</div></div>
          </div>
          <div className="flex gap-1.5 mt-3"><Btn size="sm" onClick={() => s.focus('building', { id: b.id })}>Zoom to building</Btn><Btn size="sm" variant="ghost" onClick={() => s.selectBuilding(null)}>Deselect</Btn></div>
        </div>
      )}
      <H>Point</H>
      {!info ? <div className="text-sm text-fg-muted flex items-center gap-2"><Spinner /> Querying…</div> : (
        <>
          <Row k="Latitude" v={fmtLat(info.lat)} /><Row k="Longitude" v={fmtLon(info.lon)} /><Row k="Local X / Y" v={`${fmt(info.x, 0)} / ${fmt(info.y, 0)} m`} /><Row k="Image pixel" v={`${fmt(info.px, 0)}, ${fmt(info.py, 0)}`} />
          <Row k="Elevation (ground)" v={<b>{fmt(info.elevation)} m</b>} /><Row k="Surface (DSM)" v={`${fmt(info.surface_elevation)} m`} />
          <Row k="Slope" v={<b>{fmt(info.slope_deg)}° ({fmt(info.slope_pct, 0)}%)</b>} /><Row k="Aspect" v={`${info.aspect} (${fmt(info.aspect_deg, 0)}°)`} /><Row k="Slope class" v={info.slope_class} />
          <Row k="Confidence" v={`${fmt(info.confidence * 100, 0)}%`} /><Row k="Land cover" v={info.landcover} />{info.region && <Row k="Region" v={info.region} />}
          <div className="flex gap-1.5 mt-3"><Btn size="sm" onClick={() => s.focus('selection')}>Zoom to selection</Btn><Btn size="sm" variant="ghost" onClick={() => s.clearSelection()}>Clear</Btn></div>
        </>
      )}
      {scene && <p className="text-[11px] text-fg-faint mt-3">Elevation values come from the {scene.calibration.status === 'calibrated' ? 'GCP-calibrated' : scene.calibration.status.replace(/_/g, ' ')} model.</p>}
    </div>
  )
}

export function MeasurePanel() {
  const s = useApp(); const { measurements, tool, draft } = s
  const desc: Record<string, string> = { point: 'Click to drop a point marker with coordinates, elevation and slope.', distance: 'Click a start and an end point.', area: 'Click polygon vertices, then double-click (or press Finish).', height: 'Click a ground point, then the object top.', gcp: 'Click an image point to add a ground control point.', select: 'Choose a measurement tool from the toolbar above the viewers.' }
  return (
    <div>
      <div className="text-sm text-fg-muted mb-2">{desc[tool]}</div>
      {tool === 'area' && <div className="flex gap-1.5 mb-3"><Btn size="sm" variant="primary" disabled={draft.length < 3} onClick={() => s.finishArea()}>Finish area ({draft.length} pts)</Btn><Btn size="sm" onClick={() => s.cancelDraft()}>Cancel</Btn></div>}
      <H>Measurements ({measurements.length})</H>
      {measurements.length === 0 && <div className="text-sm text-fg-faint">None yet.</div>}
      <div className="space-y-2">
        {measurements.map((m) => {
          const r = m.result
          return (
            <div key={m.id} className="border border-ink-line rounded p-2 bg-ink/50">
              <div className="flex justify-between items-center"><div className="text-sm font-medium truncate">{m.label}</div><div className="flex items-center gap-1"><Badge>{m.type}</Badge><button aria-label="Delete measurement" className="text-fg-faint hover:text-bad" onClick={() => s.removeMeasurement(m.id)}><Trash2 size={13} /></button></div></div>
              <div className="text-xs text-fg-muted mt-1 num space-y-0.5">
                {m.type === 'point' && <><div>{fmtLat(r.lat)} · {fmtLon(r.lon)}</div><div>Elev {fmt(r.elevation)} m · slope {fmt(r.slope_deg)}° · X/Y {fmt(r.x, 0)}/{fmt(r.y, 0)}</div></>}
                {m.type === 'distance' && <><div className="text-sm text-amber font-semibold">Distance: {fmtLen(r.distance_m)}</div><div>3D {fmtLen(r.distance_3d_m)} · Δelev {fmt(r.elevation_diff_m)} m · grade {fmt(r.grade_pct)}%</div></>}
                {m.type === 'area' && <><div className="text-sm text-amber font-semibold">Area: {fmtArea(r.area_m2)}</div><div>Perimeter {fmtLen(r.perimeter_m)} · mean slope {fmt(r.mean_slope_deg)}° · mean elev {fmt(r.mean_elevation)} m</div></>}
                {m.type === 'height' && <><div className="text-sm text-steel-strong font-semibold">Height difference: {fmt(r.height_m)} m</div><div>Ground {fmt(r.ground_elevation)} m → top {fmt(r.top_elevation)} m</div>{r.warning && <div className="text-warn">{r.warning}</div>}</>}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

const MODES: ViewMode[] = ['rgb', 'depth', 'elevation', 'dsm', 'slope', 'contours', 'hillshade', 'confidence', 'buildings']
export function LayersPanel() {
  const s = useApp(); const { scene, overlays, viewMode } = s; if (!scene) return null
  return (
    <div>
      <H>Visualization mode</H>
      <div className="grid grid-cols-3 gap-1">{MODES.map((m) => <button key={m} onClick={() => s.setViewMode(m)} className={cx('px-1.5 py-1.5 text-xs rounded border', viewMode === m && !s.viewImage ? 'border-steel bg-steel/20 text-steel-strong' : 'border-ink-line text-fg-muted hover:bg-ink-raised')}>{MODE_LABEL[m]}</button>)}</div>
      <H>2D display</H>
      <Slider label="Base layer opacity" value={s.baseOpacity} min={0.1} max={1} step={0.05} onChange={(v) => s.set({ baseOpacity: v })} format={(v) => `${Math.round(v * 100)}%`} />
      <div className="mt-2"><div className="text-xs text-fg-muted mb-1">Blend a second layer</div>
        <select className="w-full" value={s.overlayLayer} onChange={(e) => s.set({ overlayLayer: e.target.value as any })}><option value="none">None</option>{['depth', 'elevation', 'dsm', 'slope', 'hillshade', 'confidence'].map((l) => <option key={l} value={l}>{l}</option>)}</select>
        {s.overlayLayer !== 'none' && <div className="mt-2"><Slider label="Overlay opacity" value={s.overlayOpacity} min={0.05} max={1} step={0.05} onChange={(v) => s.set({ overlayOpacity: v })} format={(v) => `${Math.round(v * 100)}%`} /></div>}
      </div>
      <H>Vector overlays</H>
      <Toggle label="Buildings" checked={overlays.buildings} onChange={(v) => s.patchOverlays({ buildings: v })} /><Toggle label="Contours" checked={overlays.contours} onChange={(v) => { s.patchOverlays({ contours: v }); s.patchTerrain({ contours: v }) }} />
      <Toggle label="Roads" checked={overlays.roads} onChange={(v) => s.patchOverlays({ roads: v })} /><Toggle label="GCP markers" checked={overlays.gcps} onChange={(v) => s.patchOverlays({ gcps: v })} />
      <Toggle label="Measurements" checked={overlays.measurements} onChange={(v) => s.patchOverlays({ measurements: v })} /><Toggle label="Labels" checked={overlays.labels} onChange={(v) => { s.patchOverlays({ labels: v }); s.patchTerrain({ labels: v }) }} />
      <H>Contour interval</H>
      <Segmented value={s.contourInterval} onChange={(v) => s.setContourInterval(v)} options={[{ value: 5, label: '5 m' }, { value: 10, label: '10 m' }, { value: 20, label: '20 m' }]} />
      <div className="text-[11px] text-fg-faint mt-1">{s.contours ? `${s.contours.count} levels from ${fmt(s.contours.levels[0]?.elevation, 0)} to ${fmt(s.contours.levels.at(-1)?.elevation, 0)} m. Index contours are highlighted.` : ''}</div>
      {scene.additional_views.length > 0 && <>
        <H>Supplementary views</H>
        <div className="grid grid-cols-2 gap-2">{scene.additional_views.map((v) => (
          <button key={v.id} onClick={() => s.set({ viewImage: s.viewImage === v.id ? null : v.id })} className={cx('text-left rounded border overflow-hidden', s.viewImage === v.id ? 'border-amber' : 'border-ink-line')}>
            <img src={url(v.url)} alt={v.direction} className="w-full h-16 object-cover" /><div className="text-xs px-1.5 py-0.5 text-fg-muted">From {v.direction}</div></button>))}</div>
        <div className="text-[11px] text-fg-faint mt-1">Shown in 2D on click, and as floating frames in the 3D scene.</div>
      </>}
    </div>
  )
}

export function TerrainPanel() {
  const s = useApp(); const t = s.terrain; const [coordOpen, setCoordOpen] = useState(false)
  const scene = s.scene!; const [reg, setReg] = useState(scene.regions[0]?.id ?? '')
  return (
    <div>
      <H>Vertical exaggeration</H>
      <Segmented value={t.exag} onChange={(v) => s.patchTerrain({ exag: v })} options={[0.5, 1, 2, 5].map((v) => ({ value: v, label: `${v}x` }))} />
      <div className="text-[11px] text-amber mt-1 flex items-center gap-1"><Info size={11} /> Visualization only. Measured values are unchanged.</div>
      <div className="mt-3"><Slider label="Terrain smoothing" value={t.smooth} min={0} max={4} onChange={(v) => s.patchTerrain({ smooth: v })} format={(v) => (v ? `${v} pass${v > 1 ? 'es' : ''}` : 'off')} /></div>
      <H>Texture</H>
      <div className="grid grid-cols-3 gap-1">{(['auto', 'rgb', 'elevation', 'slope', 'hillshade', 'grayscale'] as const).map((x) => <button key={x} onClick={() => s.patchTerrain({ texture: x })} className={cx('px-1.5 py-1.5 text-xs rounded border capitalize', t.texture === x ? 'border-steel bg-steel/20 text-steel-strong' : 'border-ink-line text-fg-muted hover:bg-ink-raised')}>{x === 'auto' ? 'Follow view' : x}</button>)}</div>
      <H>Mesh</H>
      <Segmented value={t.meshRes} onChange={(v) => s.patchTerrain({ meshRes: v })} options={[{ value: 128, label: 'Low' }, { value: 256, label: 'Medium' }, { value: 512, label: 'High' }]} />
      <div className="mt-2"><Segmented value={t.source} onChange={(v) => s.patchTerrain({ source: v })} options={[{ value: 'dem', label: 'Bare-earth DEM', title: 'Ground mesh with buildings and trees as separate objects' }, { value: 'dsm', label: 'DSM surface', title: 'Buildings and canopy baked into the surface' }]} /></div>
      <H>Show</H>
      <Toggle label="Buildings" checked={t.buildings} onChange={(v) => s.patchTerrain({ buildings: v })} /><Toggle label="Roads" checked={t.roads} onChange={(v) => s.patchTerrain({ roads: v })} /><Toggle label="Water" checked={t.water} onChange={(v) => s.patchTerrain({ water: v })} />
      <Toggle label="Vegetation" checked={t.trees} onChange={(v) => s.patchTerrain({ trees: v })} /><Toggle label="Contours" checked={t.contours} onChange={(v) => { s.patchTerrain({ contours: v }); s.patchOverlays({ contours: v }) }} />
      <Toggle label="Labels" checked={t.labels} onChange={(v) => { s.patchTerrain({ labels: v }); s.patchOverlays({ labels: v }) }} /><Toggle label="Shadows" checked={t.shadows} onChange={(v) => s.patchTerrain({ shadows: v })} /><Toggle label="Supplementary view frames" checked={t.views} onChange={(v) => s.patchTerrain({ views: v })} />
      <H>Zoom</H>
      <div className="grid grid-cols-2 gap-1.5">
        <Btn size="sm" onClick={() => s.focus('scene')}>Zoom to scene</Btn><Btn size="sm" onClick={() => s.focus('reset')}>Reset view</Btn>
        <Btn size="sm" disabled={!s.selection.point} onClick={() => s.focus('selection')}>Zoom to selection</Btn><Btn size="sm" onClick={() => setCoordOpen(true)}>Zoom to coordinates</Btn>
      </div>
      <div className="flex gap-1.5 mt-1.5"><select className="flex-1" value={reg} onChange={(e) => setReg(e.target.value)}>{scene.regions.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</select><Btn size="sm" onClick={() => { const r = scene.regions.find((q) => q.id === reg); if (r) s.focus('region', { bbox: r.bbox }) }}>Zoom to region</Btn></div>
      <div className="flex gap-1.5 mt-1.5"><select className="flex-1" value={s.selection.buildingId ?? ''} onChange={(e) => e.target.value && s.selectBuilding(e.target.value)}><option value="">Select building…</option>{s.buildings.map((b) => <option key={b.id} value={b.id}>{b.id} ({fmt(b.height)} m)</option>)}</select><Btn size="sm" disabled={!s.selection.buildingId} onClick={() => s.focus('building')}>Zoom to building</Btn></div>
      <CoordsDialog open={coordOpen} onClose={() => setCoordOpen(false)} />
    </div>
  )
}

function CoordsDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const s = useApp(); const c = s.scene!.center; const [lat, setLat] = useState(String(c.lat.toFixed(5))); const [lon, setLon] = useState(String(c.lon.toFixed(5)))
  const go = () => { const [x, y] = lonLatToXY(s.scene!, Number(lon), Number(lat)); if (!(x >= 0 && y >= 0 && x <= s.scene!.size_m && y <= s.scene!.size_m)) return s.notify('Those coordinates are outside the scene bounds', 'error'); s.focus('coords', { x, y }); s.selectPoint(x, y); onClose() }
  const b = s.scene!.bounds
  return (
    <Modal open={open} onClose={onClose} title="Zoom to coordinates" width="max-w-sm">
      <div className="space-y-3 text-sm"><label className="block">Latitude<input className="w-full mt-1" value={lat} onChange={(e) => setLat(e.target.value)} /></label><label className="block">Longitude<input className="w-full mt-1" value={lon} onChange={(e) => setLon(e.target.value)} /></label>
        <div className="text-xs text-fg-faint">Scene bounds: {b.south.toFixed(4)} to {b.north.toFixed(4)} N, {b.west.toFixed(4)} to {b.east.toFixed(4)} E</div><Btn variant="primary" onClick={go}>Go</Btn></div>
    </Modal>
  )
}

export function SunPanel() {
  const s = useApp(); const sun = s.sun; const cur = sunAt(sun.samples, sun.minutes)
  const b = s.buildings.find((q) => q.id === s.selection.buildingId)
  return (
    <div>
      <div className="text-[11px] text-fg-faint mb-3">Simulated sun illumination for visualization. Not historical shadow imagery.</div>
      <label className="block text-xs text-fg-muted mb-1">Date</label>
      <input type="date" className="w-full" value={sun.date} onChange={(e) => e.target.value && s.fetchSun(e.target.value)} />
      <H>Time of day</H>
      <input type="range" className="w-full" min={360} max={1080} step={5} value={sun.minutes} onChange={(e) => s.patchSun({ minutes: Number(e.target.value), playing: false })} aria-label="Time of day" />
      <div className="flex justify-between text-[11px] text-fg-faint num"><span>06:00</span><span>12:00</span><span>18:00</span></div>
      <div className="flex items-center justify-between mt-2"><div className="text-lg num font-semibold">{hhmm(sun.minutes)}</div>
        <div className="flex gap-1.5"><Btn size="sm" variant={sun.playing ? 'default' : 'primary'} onClick={() => s.patchSun({ playing: !sun.playing })}>{sun.playing ? <><Pause size={13} />Pause</> : <><Play size={13} />Play day</>}</Btn></div></div>
      <div className="mt-3 space-y-3"><Slider label="Sun intensity" value={sun.intensity} min={0.2} max={1.6} step={0.05} onChange={(v) => s.patchSun({ intensity: v })} format={(v) => `${Math.round(v * 100)}%`} />
        <Slider label="Shadow intensity" value={sun.shadowIntensity} min={0} max={1} step={0.05} onChange={(v) => s.patchSun({ shadowIntensity: v })} format={(v) => `${Math.round(v * 100)}%`} /><Toggle label="Cast shadows" checked={s.terrain.shadows} onChange={(v) => s.patchTerrain({ shadows: v })} /></div>
      <H>Sun position</H>
      <Row k="Azimuth" v={`${fmt(cur.az, 1)}°`} /><Row k="Elevation" v={cur.el > 0 ? `${fmt(cur.el, 1)}°` : 'below horizon'} /><Row k="Sunrise / sunset" v={`${sun.sunrise ?? '-'} / ${sun.sunset ?? '-'}`} /><Row k="Solar noon" v={sun.noon ?? '-'} />
      {b && cur.el > 0 && <Row k={`${b.id} shadow length`} v={`${fmt(b.height / Math.tan((Math.max(cur.el, 1.5) * Math.PI) / 180), 1)} m`} />}
      {s.layout === '2d' && <div className="text-xs text-warn mt-3 flex gap-1.5"><AlertTriangle size={13} className="shrink-0 mt-0.5" />Shadows appear in the 3D view. Switch layout to Split or 3D.</div>}
    </div>
  )
}

export function GcpPanel() {
  const s = useApp(); const cal = s.scene!.calibration
  const tone = cal.status === 'calibrated' ? 'ok' : cal.status === 'poor_fit' ? 'bad' : 'amber'
  const [lat, setLat] = useState(''), [lon, setLon] = useState(''), [el, setEl] = useState('')
  const pxToLl = (x: number, y: number) => xyToLonLat(s.scene!, x, y)
  return (
    <div>
      <div className="flex items-center gap-2 flex-wrap"><Badge tone={tone as any}>{cal.status.replace(/_/g, ' ')}</Badge>{cal.pending && <Badge tone="amber">changes pending</Badge>}</div>
      <div className="mt-2"><Row k="Residual RMSE" v={cal.rmse === null ? '-' : `${fmt(cal.rmse, 2)} m`} /><Row k="Max residual" v={cal.max_abs === null ? '-' : `${fmt(cal.max_abs, 2)} m`} /><Row k="GCPs used" v={`${cal.n_gcp} of ${cal.n_gcp_total}`} /><Row k="Scale / offset" v={`${fmt(cal.a, 1)} / ${fmt(cal.b, 1)}`} /></div>
      {cal.note && <div className="text-xs text-fg-muted mt-2 flex gap-1.5"><Info size={12} className="shrink-0 mt-0.5" />{cal.note}</div>}
      <div className="flex gap-1.5 mt-3"><Btn size="sm" variant="primary" onClick={() => s.recalibrate()} disabled={cal.n_gcp_total < 2}>Recalibrate</Btn><Btn size="sm" active={s.tool === 'gcp'} onClick={() => s.setTool(s.tool === 'gcp' ? 'select' : 'gcp')}><Crosshair size={13} />Add GCP on map</Btn></div>
      <H>Ground control points</H>
      <div className="space-y-1.5">
        {s.gcps.map((g) => {
          const res = cal.residuals.find((r) => r.id === g.id)
          return (
            <div key={g.id} className={cx('border border-ink-line rounded p-2 text-xs', g.enabled === false && 'opacity-50')}>
              <div className="flex justify-between items-center"><b className="text-ok">{g.label}</b><div className="flex items-center gap-2"><label className="flex items-center gap-1 text-fg-muted"><input type="checkbox" checked={g.enabled !== false} onChange={(e) => s.toggleGcp(g.id, e.target.checked)} />use</label><button aria-label="Delete GCP" className="text-fg-faint hover:text-bad" onClick={() => s.removeGcp(g.id)}><Trash2 size={12} /></button></div></div>
              <div className="num text-fg-muted mt-0.5">{fmtLat(g.lat)} · {fmtLon(g.lon)}</div>
              <div className="num flex justify-between"><span>Elev {fmt(g.elevation)} m</span><span className={res && Math.abs(res.residual) > 3 ? 'text-bad' : 'text-fg-muted'}>{res ? `residual ${res.residual >= 0 ? '+' : ''}${fmt(res.residual, 2)} m` : 'not in fit'}</span></div>
              <button className="text-steel hover:underline mt-0.5" onClick={() => s.focus('coords', { x: g.x, y: g.y })}>Locate</button>
            </div>
          )
        })}
        {s.gcps.length === 0 && <div className="text-sm text-fg-faint">No GCPs. Add at least 3 well-spread points to calibrate scale.</div>}
      </div>
      <H>Add by coordinates</H>
      <div className="grid grid-cols-3 gap-1.5"><input placeholder="Lat" value={lat} onChange={(e) => setLat(e.target.value)} /><input placeholder="Lon" value={lon} onChange={(e) => setLon(e.target.value)} /><input placeholder="Elev m" value={el} onChange={(e) => setEl(e.target.value)} /></div>
      <Btn size="sm" className="mt-1.5" onClick={async () => { if (await s.submitGcp({ lat: Number(lat), lon: Number(lon), elevation: Number(el) })) { setLat(''); setLon(''); setEl('') } }} disabled={!lat || !lon || !el}>Add GCP</Btn>
      <div className="text-[11px] text-fg-faint mt-3">Calibration fits elevation = a × relative depth + b to the GCPs. Adding a wrong GCP will visibly degrade the fit: try it, then remove it.</div>
    </div>
  )
}

export function GcpDialog() {
  const s = useApp(); const p = s.pendingGcp; const [el, setEl] = useState(''); const [label, setLabel] = useState('')
  useEffect(() => { if (p && s.dem) { setEl('' + Math.round(sampleElev(s, p.x, p.y) * 10) / 10); setLabel('') } }, [p]) // eslint-disable-line
  if (!p || !s.scene) return null
  const [lon, lat] = xyToLonLat(s.scene, p.x, p.y)
  return (
    <Modal open title="Add ground control point" onClose={() => s.set({ pendingGcp: null })} width="max-w-md">
      <div className="space-y-3 text-sm">
        <div className="text-fg-muted">Image point ({fmt(p.x / s.scene.mpp, 0)}, {fmt((s.scene.size_m - p.y) / s.scene.mpp, 0)} px). Enter the surveyed position and elevation.</div>
        <div className="grid grid-cols-2 gap-2"><label>Latitude<input id="gl" className="w-full mt-1" defaultValue={lat.toFixed(6)} /></label><label>Longitude<input id="go" className="w-full mt-1" defaultValue={lon.toFixed(6)} /></label></div>
        <label className="block">Surveyed elevation (m)<input className="w-full mt-1" value={el} onChange={(e) => setEl(e.target.value)} /></label>
        <label className="block">Label (optional)<input className="w-full mt-1" value={label} onChange={(e) => setLabel(e.target.value)} /></label>
        <div className="text-xs text-fg-faint">Prefilled with this point's coordinates and the current model elevation; edit to the surveyed values.</div>
        <div className="flex gap-2 justify-end"><Btn onClick={() => s.set({ pendingGcp: null })}>Cancel</Btn>
          <Btn variant="primary" disabled={el === '' || Number.isNaN(Number(el))} onClick={() => s.submitGcp({ lat: Number((document.getElementById('gl') as HTMLInputElement).value), lon: Number((document.getElementById('go') as HTMLInputElement).value), elevation: Number(el), label: label || undefined })}>Add GCP</Btn></div>
      </div>
    </Modal>
  )
}
import { sampleGrid } from '../../lib/geo'
const sampleElev = (s: ReturnType<typeof useApp.getState>, x: number, y: number) => (s.dem ? sampleGrid(s.dem, x, y) : 0)

const PRESETS = ['Describe the terrain around the buildings.', 'Describe the buildings.', 'Describe the slopes.', 'Describe the river.', 'Describe high-elevation regions.', 'Describe the vegetation and land cover.']
export function AskPanel() {
  const s = useApp(); const [q, setQ] = useState(PRESETS[0]); const [busy, setBusy] = useState(false); const [res, setRes] = useState<any>(null)
  const ask = async (text = q) => {
    setBusy(true); setQ(text)
    try { setRes(await api.caption({ project_id: s.projectId, query: text, point: s.selection.point, building_id: s.selection.buildingId })) } catch (e: any) { s.notify(e.message, 'error') } finally { setBusy(false) }
  }
  return (
    <div>
      <div className="text-sm text-fg-muted mb-2">Ask about this image. Answers are generated from the loaded scene data{s.selection.point ? ' and your current selection' : ''}.</div>
      <textarea className="w-full h-16 resize-none" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Describe the terrain around the buildings…" />
      <div className="flex flex-wrap gap-1 my-2">{PRESETS.map((p) => <button key={p} className="text-[11px] px-1.5 py-0.5 rounded-full border border-ink-line text-fg-muted hover:bg-ink-raised" onClick={() => ask(p)}>{p.replace('Describe ', '').replace('.', '')}</button>)}</div>
      <Btn variant="primary" onClick={() => ask()} disabled={busy || !q.trim()}>{busy ? <Spinner /> : <Sparkles size={14} />}Ask about this image</Btn>
      {res && <div className="mt-3 border border-ink-line rounded p-3 bg-ink/50"><Badge tone="amber">{res.label}</Badge><p className="text-sm mt-2 leading-relaxed">{res.caption}</p><div className="text-[11px] text-fg-faint mt-2">Focus: {res.focus.join(', ')}</div></div>}
    </div>
  )
}
