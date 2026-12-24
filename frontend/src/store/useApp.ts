import { create } from 'zustand'
import { api } from '../api/client'
import type { Building, ChatMsg, ContoursXY, GCP, Layer, Measurement, PointInfo, Project, SceneInfo, Vectors } from '../api/types'
import { Grid, buildingAt, makeGrid, setCoordFormat } from '../lib/geo'

export type Page = 'dashboard' | 'workspace' | 'viewer2d' | 'viewer3d' | 'datasets' | 'assistant' | 'accuracy' | 'timeseries' | 'news' | 'export' | 'settings'
export type ViewMode = 'rgb' | 'depth' | 'elevation' | 'dsm' | 'slope' | 'contours' | 'hillshade' | 'confidence' | 'buildings'
export type Tool = 'select' | 'point' | 'distance' | 'area' | 'height' | 'gcp'
export type Layout = '2d' | 'split' | '3d'
export type Nav = 'orbit' | 'firstPerson' | 'drone'
export type Texture = 'auto' | 'rgb' | 'elevation' | 'slope' | 'hillshade' | 'grayscale'

export interface FocusReq { kind: 'scene' | 'region' | 'building' | 'selection' | 'coords' | 'reset'; nonce: number; bbox?: [number, number, number, number]; x?: number; y?: number; id?: string }
export interface Settings { coordFormat: 'dd' | 'dms'; defaultExag: number; defaultMeshRes: number; defaultLayout: Layout; reduceMotion: boolean }
const DEFAULT_SETTINGS: Settings = { coordFormat: 'dd', defaultExag: 1, defaultMeshRes: 256, defaultLayout: 'split', reduceMotion: false }
function loadSettings(): Settings {
  try { return { ...DEFAULT_SETTINGS, ...JSON.parse(localStorage.getItem('dw.settings') || '{}') } } catch { return DEFAULT_SETTINGS }
}
const initial = loadSettings()
setCoordFormat(initial.coordFormat)

export interface SunState { date: string; minutes: number; intensity: number; shadowIntensity: number; playing: boolean; samples: { minutes: number; azimuth: number; elevation: number }[]; sunrise: string | null; sunset: string | null; noon: string | null }

interface AppState {
  page: Page; backend: 'unknown' | 'ok' | 'down'; loading: string | null; toast: { msg: string; kind: 'info' | 'error' | 'ok' } | null
  projects: Project[]; projectId: string | null; project: Project | null; scene: SceneInfo | null
  dem: Grid | null; dsm: Grid | null; buildings: Building[]; vectors: Vectors | null; contours: ContoursXY | null; contourInterval: 5 | 10 | 20
  gcps: GCP[]; measurements: Measurement[]
  processing: { pid: string; polling: boolean } | null; pipeline: Project['pipeline']; newAnalysisOpen: boolean
  layout: Layout; viewMode: ViewMode; viewImage: string | null; baseOpacity: number; overlayLayer: 'none' | Layer; overlayOpacity: number
  overlays: { buildings: boolean; contours: boolean; roads: boolean; gcps: boolean; labels: boolean; measurements: boolean; water: boolean }
  terrain: { exag: number; smooth: number; texture: Texture; meshRes: number; source: 'dem' | 'dsm'; shadows: boolean; buildings: boolean; roads: boolean; water: boolean; contours: boolean; labels: boolean; trees: boolean; views: boolean }
  nav: Nav; flight: { alt: number; agl: number; speed: number; heading: number }
  selection: { point: { x: number; y: number } | null; buildingId: string | null; info: PointInfo | null }
  hover: { x: number; y: number; source: '2d' | '3d' } | null
  tool: Tool; draft: [number, number][]; pendingGcp: { x: number; y: number } | null
  focusReq: FocusReq | null; sun: SunState; chat: ChatMsg[]; settings: Settings; pendingCapture: null | '3d' | '2d'; rightTab: string

  set: (p: Partial<AppState>) => void
  notify: (msg: string, kind?: 'info' | 'error' | 'ok') => void
  go: (p: Page) => void
  init: () => Promise<void>
  checkBackend: () => Promise<void>
  refreshProjects: () => Promise<void>
  loadProject: (id: string, opts?: { keepView?: boolean }) => Promise<void>
  loadDemo: () => Promise<void>
  startProcessing: (pid: string, mode: string) => Promise<void>
  setContourInterval: (i: 5 | 10 | 20) => Promise<void>
  setViewMode: (m: ViewMode) => void
  setTool: (t: Tool) => void
  patchTerrain: (p: Partial<AppState['terrain']>) => void
  patchOverlays: (p: Partial<AppState['overlays']>) => void
  patchSun: (p: Partial<SunState>) => void
  fetchSun: (date?: string) => Promise<void>
  selectPoint: (x: number, y: number) => Promise<void>
  selectBuilding: (id: string | null) => void
  clearSelection: () => void
  mapClick: (x: number, y: number) => Promise<void>
  finishArea: () => Promise<void>
  cancelDraft: () => void
  addMeasurement: (type: string, pts: [number, number][], label?: string) => Promise<void>
  removeMeasurement: (id: string) => Promise<void>
  submitGcp: (v: { lat?: number; lon?: number; x?: number; y?: number; elevation: number; label?: string }) => Promise<boolean>
  removeGcp: (id: string) => Promise<void>
  toggleGcp: (id: string, en: boolean) => Promise<void>
  recalibrate: () => Promise<void>
  focus: (k: FocusReq['kind'], extra?: Partial<FocusReq>) => void
  sendChat: (text: string) => Promise<void>
  saveSettings: (p: Partial<Settings>) => void
}

const today = '2026-03-21'
let toastTimer: any = null
let healthTimer: any = null

export const useApp = create<AppState>((set, get) => ({
  page: 'dashboard', backend: 'unknown', loading: null, toast: null,
  projects: [], projectId: null, project: null, scene: null, dem: null, dsm: null, buildings: [], vectors: null, contours: null, contourInterval: 10, gcps: [], measurements: [],
  processing: null, pipeline: null, newAnalysisOpen: false,
  layout: initial.defaultLayout, viewMode: 'rgb', viewImage: null, baseOpacity: 1, overlayLayer: 'none', overlayOpacity: 0.5,
  overlays: { buildings: true, contours: false, roads: true, gcps: true, labels: false, measurements: true, water: true },
  terrain: { exag: initial.defaultExag, smooth: 0, texture: 'auto', meshRes: initial.defaultMeshRes, source: 'dem', shadows: true, buildings: true, roads: true, water: true, contours: false, labels: false, trees: true, views: true },
  nav: 'orbit', flight: { alt: 0, agl: 0, speed: 0, heading: 0 },
  selection: { point: null, buildingId: null, info: null }, hover: null,
  tool: 'select', draft: [], pendingGcp: null, focusReq: null,
  sun: { date: today, minutes: 13 * 60, intensity: 1, shadowIntensity: 0.85, playing: false, samples: [], sunrise: null, sunset: null, noon: null },
  chat: [], settings: initial, pendingCapture: null, rightTab: 'inspect',

  set: (p) => set(p),
  notify: (msg, kind = 'info') => { clearTimeout(toastTimer); set({ toast: { msg, kind } }); toastTimer = setTimeout(() => set({ toast: null }), kind === 'error' ? 6000 : 3200) },
  go: (page) => {
    if (page === 'viewer2d') set({ page: 'workspace', layout: '2d' })
    else if (page === 'viewer3d') set({ page: 'workspace', layout: '3d' })
    else set({ page })
  },

  init: async () => {
    await get().checkBackend()
    if (get().backend === 'ok') await get().refreshProjects()
    // Periodic health re-check (spec 28: detect both disconnect and automatic reconnect without a page reload).
    if (!healthTimer) healthTimer = setInterval(() => { void get().checkBackend() }, 8000)
  },
  checkBackend: async () => {
    const was = get().backend
    try {
      await api.health(); set({ backend: 'ok' })
      if (was === 'down') { get().notify('Backend reconnected', 'ok'); await get().refreshProjects() }
    } catch { set({ backend: 'down' }) }
  },
  refreshProjects: async () => { try { const r = await api.projects(); set({ projects: r.projects }) } catch { /* ignore */ } },

  loadProject: async (id, opts) => {
    set({ loading: 'Loading scene...' })
    try {
      const p: Project = await api.project(id)
      if (!p.scene) throw new Error(p.error || 'This project has no processed scene yet.')
      const sc = p.scene
      const [dem, dsm, b, v, c, g, m] = await Promise.all([
        api.grid(id, 'dem', sc.version), api.grid(id, 'dsm', sc.version), api.buildings(id), api.vectors(id), api.contours(id, get().contourInterval), api.gcps(id), api.measurements(id),
      ])
      const keep = !!opts?.keepView
      set({
        projectId: id, project: p, scene: sc, dem: makeGrid(dem, sc.grid_n, sc.size_m), dsm: makeGrid(dsm, sc.grid_n, sc.size_m), buildings: b.buildings, vectors: v, contours: c, gcps: g.gcps, measurements: m.measurements,
        ...(keep ? {} : { selection: { point: null, buildingId: null, info: null }, draft: [], viewImage: null, hover: null, tool: 'select' as Tool }), loading: null,
      })
      get().fetchSun()
      get().refreshProjects()
    } catch (e: any) { set({ loading: null }); get().notify(e.message, 'error') }
  },
  loadDemo: async () => {
    await get().loadProject('demo')
    if (get().scene) { set({ page: 'workspace' }); get().notify('Demo scene loaded: Nandipur Test Region (synthetic)', 'ok') }
  },
  startProcessing: async (pid, mode) => {
    try {
      const p = await api.process(pid, mode); set({ processing: { pid, polling: true }, pipeline: p.pipeline })
      const tick = async () => {
        if (!get().processing) return
        try {
          const q: Project = await api.project(pid); set({ pipeline: q.pipeline })
          if (q.status === 'processing') return void setTimeout(tick, 450)
          set({ processing: null })
          if (q.status === 'ready') { await get().loadProject(pid); set({ page: 'workspace' }); get().notify('Processing complete', 'ok') } else get().notify(q.error || 'Processing failed', 'error')
        } catch (e: any) { set({ processing: null }); get().notify(e.message, 'error') }
      }
      setTimeout(tick, 350)
    } catch (e: any) { get().notify(e.message, 'error') }
  },

  setContourInterval: async (i) => {
    set({ contourInterval: i }); const pid = get().projectId; if (!pid) return
    try { set({ contours: await api.contours(pid, i) }) } catch (e: any) { get().notify(e.message, 'error') }
  },
  setViewMode: (m) => set({ viewMode: m, viewImage: null, ...(m === 'contours' ? { overlays: { ...get().overlays, contours: true }, terrain: { ...get().terrain, contours: true } } : {}) }),
  setTool: (t) => set({ tool: t, draft: [] }),
  patchTerrain: (p) => set({ terrain: { ...get().terrain, ...p } }),
  patchOverlays: (p) => set({ overlays: { ...get().overlays, ...p } }),
  patchSun: (p) => set({ sun: { ...get().sun, ...p } }),
  fetchSun: async (date) => {
    const pid = get().projectId; if (!pid) return; const d = date ?? get().sun.date
    try {
      const r = await api.shadows({ project_id: pid, date: d })
      set({ sun: { ...get().sun, date: d, samples: r.samples, sunrise: r.sunrise, sunset: r.sunset, noon: r.solar_noon } })
    } catch (e: any) { get().notify(e.message, 'error') }
  },

  selectPoint: async (x, y) => {
    const pid = get().projectId; if (!pid) return
    const b = buildingAt(get().buildings, x, y)
    set({ selection: { point: { x, y }, buildingId: b ? b.id : null, info: null } })
    try {
      const r = await api.slopePoint(pid, x, y); const cur = get().selection.point
      if (cur && cur.x === x && cur.y === y) set({ selection: { ...get().selection, info: r.point } })
    } catch (e: any) { get().notify(e.message, 'error') }
  },
  selectBuilding: (id) => {
    if (!id) return set({ selection: { point: null, buildingId: null, info: null } })
    const b = get().buildings.find((q) => q.id === id); if (!b) return
    get().selectPoint(b.centroid[0], b.centroid[1]).then(() => set({ selection: { ...get().selection, buildingId: id } }))
    set({ selection: { point: { x: b.centroid[0], y: b.centroid[1] }, buildingId: id, info: null }, rightTab: 'inspect' })
  },
  clearSelection: () => set({ selection: { point: null, buildingId: null, info: null }, draft: [] }),

  mapClick: async (x, y) => {
    const s = get(); if (!s.scene) return
    x = Math.max(0, Math.min(s.scene.size_m, x)); y = Math.max(0, Math.min(s.scene.size_m, y))
    switch (s.tool) {
      case 'select': await s.selectPoint(x, y); set({ rightTab: 'inspect' }); break
      case 'point': await s.addMeasurement('point', [[x, y]]); await s.selectPoint(x, y); break
      case 'distance': case 'height': {
        const d: [number, number][] = [...s.draft, [x, y]]
        if (d.length < 2) set({ draft: d })
        else { set({ draft: [] }); await s.addMeasurement(s.tool, d) }
        break
      }
      case 'area': set({ draft: [...s.draft, [x, y]] }); break
      case 'gcp': set({ pendingGcp: { x, y } }); break
    }
  },
  finishArea: async () => {
    const d = get().draft.filter((p, i, a) => i === 0 || Math.hypot(p[0] - a[i - 1][0], p[1] - a[i - 1][1]) > 1)
    if (d.length < 3) return get().notify('An area needs at least 3 points', 'error')
    set({ draft: [] }); await get().addMeasurement('area', d)
  },
  cancelDraft: () => set({ draft: [] }),
  addMeasurement: async (type, pts, label) => {
    const pid = get().projectId; if (!pid) return
    try { const m = await api.measure({ project_id: pid, type, points_xy: pts, label }); set({ measurements: [...get().measurements, m], rightTab: 'measure' }) } catch (e: any) { get().notify(e.message, 'error') }
  },
  removeMeasurement: async (id) => {
    const pid = get().projectId; if (!pid) return
    try { await api.deleteMeasurement(pid, id); set({ measurements: get().measurements.filter((m) => m.id !== id) }) } catch (e: any) { get().notify(e.message, 'error') }
  },

  submitGcp: async (v) => {
    const pid = get().projectId; if (!pid) return false
    try {
      await api.addGcp({ project_id: pid, ...v }); const g = await api.gcps(pid)
      set({ gcps: g.gcps, scene: get().scene ? { ...get().scene!, calibration: g.calibration } : null, pendingGcp: null, rightTab: 'gcp' }); get().notify('GCP added. Press Recalibrate to apply.', 'ok'); return true
    } catch (e: any) { get().notify(e.message, 'error'); return false }
  },
  removeGcp: async (id) => {
    const pid = get().projectId; if (!pid) return
    try { const r = await api.deleteGcp(pid, id); set({ gcps: get().gcps.filter((g) => g.id !== id), scene: get().scene ? { ...get().scene!, calibration: r.calibration } : null }) } catch (e: any) { get().notify(e.message, 'error') }
  },
  toggleGcp: async (id, en) => {
    const pid = get().projectId; if (!pid) return
    try { const r = await api.toggleGcp(pid, id, en); set({ gcps: get().gcps.map((g) => (g.id === id ? { ...g, enabled: en } : g)), scene: get().scene ? { ...get().scene!, calibration: r.calibration } : null }) } catch (e: any) { get().notify(e.message, 'error') }
  },
  recalibrate: async () => {
    const pid = get().projectId; if (!pid) return
    set({ loading: 'Recalibrating...' })
    try { await api.calibrate(pid); await get().loadProject(pid, { keepView: true }); get().notify('Calibration applied: elevations, slopes, contours and building heights updated', 'ok') } catch (e: any) { set({ loading: null }); get().notify(e.message, 'error') }
  },

  focus: (kind, extra) => set({ focusReq: { kind, nonce: Date.now() + Math.random(), ...extra } }),
  sendChat: async (text) => {
    const pid = get().projectId; if (!pid || !text.trim()) return
    const s = get(); set({ chat: [...s.chat, { role: 'user', text }] })
    try {
      const r = await api.chat({ project_id: pid, message: text, context: { point: s.selection.point, building_id: s.selection.buildingId, view_mode: s.viewMode } })
      set({ chat: [...get().chat, { role: 'assistant', text: r.answer, locate: r.locate, suggestions: r.suggestions, label: r.generated_by }] })
    } catch (e: any) { set({ chat: [...get().chat, { role: 'assistant', text: `Error: ${e.message}` }] }) }
  },
  saveSettings: (p) => {
    const s = { ...get().settings, ...p }; localStorage.setItem('dw.settings', JSON.stringify(s)); if (p.coordFormat) setCoordFormat(p.coordFormat); set({ settings: s })
  },
}))

export const LAYER_FOR_MODE: Record<ViewMode, string> = { rgb: 'rgb', depth: 'depth', elevation: 'elevation', dsm: 'dsm', slope: 'slope', contours: 'hillshade', hillshade: 'hillshade', confidence: 'confidence', buildings: 'rgb' }
export const MODE_LABEL: Record<ViewMode, string> = { rgb: 'RGB', depth: 'Depth', elevation: 'Elevation', dsm: 'DSM', slope: 'Slope', contours: 'Contours', hillshade: 'Hillshade', confidence: 'Confidence', buildings: 'Buildings' }
