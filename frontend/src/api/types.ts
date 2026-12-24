export type Layer = 'depth' | 'elevation' | 'dsm' | 'slope' | 'hillshade' | 'confidence'
export interface Legend { label: string; unit: string; min: number; max: number; stops: [number, string][]; ticks?: string[] | null }
export interface Region { id: string; name: string; bbox: [number, number, number, number]; description: string; area_km2?: number; elev_min?: number; elev_mean?: number; elev_max?: number; mean_slope?: number }
export interface Calibration {
  a: number; b: number; mode: string; status: string; n_gcp: number; n_gcp_total: number; rmse: number | null; mae: number | null; max_abs: number | null
  residuals: { id: string; label: string; observed: number; predicted: number; residual: number }[]; version: number; pending: boolean; note?: string; prior: { a: number; b: number }
}
export interface PointLite { x: number; y: number; lat: number; lon: number; elevation: number }
export interface Stats {
  dem: { min: number; max: number; mean: number; median: number; std: number }; dsm: { min: number; max: number; mean: number; median: number; std: number }
  histogram: { lo: number; hi: number; count: number }[]; hypsometric: { area_pct: number; elevation: number }[]
  slope: { min: number; max: number; mean: number; median: number; steep_pct: number; classes: { min: number; max: number; label: string; pct: number }[] }
  buildings: { count: number; mean_height: number; max_height: number; min_height: number; total_footprint_m2: number; tallest: string | null; avg_confidence: number | null }
  confidence: { mean: number; min: number; histogram: { lo: number; hi: number; count: number }[] }
  highest_point: PointLite; lowest_point: PointLite; regions: Region[]; area_km2: number
}
export interface SceneInfo {
  id: string; name: string; kind: string; is_synthetic: boolean; district?: string; description?: string; crs: string
  bounds: { west: number; south: number; east: number; north: number }; center: { lat: number; lon: number }; origin: { lat0: number; lon0: number }
  size_m: number; img_px: number; grid_n: number; cell_m: number; mpp: number; acquisition?: any; processing?: any; regions: Region[]; warnings: string[]; disclaimer?: string; version: number
  additional_views: { id: string; filename: string; direction: string; url: string }[]; years: number[]; stats: Stats; legends: Record<string, Legend>; calibration: Calibration
  counts: { buildings: number; gcps: number; measurements: number; trees: number }; urls: Record<string, string>
}
export interface Building {
  id: string; name: string; type: string; built_year: number | null; footprint: [number, number][]; ground_elevation: number; roof_elevation: number; height: number; area: number
  confidence: number; centroid: [number, number]; lat: number; lon: number
}
export interface GCP { id: string; label: string; x: number; y: number; px: number; py: number; lat: number; lon: number; elevation: number; accuracy_m: number | null; source: string; enabled?: boolean; model_elevation?: number }
export interface Measurement { id: string; type: 'point' | 'distance' | 'area' | 'height'; label: string; points_xy: [number, number][]; result: Record<string, any>; created: string; source: string }
export interface PointInfo {
  x: number; y: number; lat: number; lon: number; px: number; py: number; elevation: number; surface_elevation: number; slope_deg: number; slope_pct: number; aspect_deg: number; aspect: string
  confidence: number; landcover: string; building_id: string | null; region: string | null; slope_class: string
}
export interface StageInfo { id: string; label: string; state: 'pending' | 'running' | 'done' | 'error'; detail: string }
export interface Pipeline { mode: string; state: 'running' | 'done' | 'error'; progress: number; stages: StageInfo[]; log: { t: string; msg: string }[]; error: string | null }
export interface ProjectFile { index: number; role: string; filename: string; direction: string; width: number; height: number; format: string; crs: string | null; bounds: any; georeferenced?: boolean; preview_url: string; size_bytes?: number }
export interface Project { id: string; name: string; source: string; status: string; mode: string | null; created: number; files: ProjectFile[]; pipeline: Pipeline | null; error?: string | null; scene?: SceneInfo; scene_ready?: boolean }
export interface ContourLevel { elevation: number; index: boolean; lines: [number, number][][] }
export interface ContoursXY { interval: number; levels: ContourLevel[]; labels: { x: number; y: number; elevation: number }[]; count: number }
export interface TreePt { x: number; y: number; h: number; r: number; kind: string }
export interface Vectors { roads: any; water: any; trees: TreePt[]; synthetic: boolean }
export interface ChatMsg { role: 'user' | 'assistant'; text: string; locate?: any; suggestions?: string[]; label?: string }
