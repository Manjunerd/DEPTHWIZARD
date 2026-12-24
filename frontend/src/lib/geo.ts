import type { SceneInfo, Building } from '../api/types'

export interface Grid { n: number; size: number; cell: number; data: Float32Array }
const M_LAT = 111320

export function makeGrid(data: Float32Array, n: number, size: number): Grid { return { n, size, cell: size / n, data } }

/** Bilinear sample at local metres (x east, y north), cell-centred, clamped at the edges. Matches the backend. */
export function sampleGrid(g: Grid, x: number, y: number): number {
  const c = x / g.cell - 0.5, r = (g.size - y) / g.cell - 0.5
  const c0 = Math.max(0, Math.min(g.n - 1, Math.floor(c))), r0 = Math.max(0, Math.min(g.n - 1, Math.floor(r)))
  const c1 = Math.min(g.n - 1, c0 + 1), r1 = Math.min(g.n - 1, r0 + 1)
  const fc = Math.max(0, Math.min(1, c - c0)), fr = Math.max(0, Math.min(1, r - r0))
  const d = g.data, n = g.n
  const a = d[r0 * n + c0] * (1 - fc) + d[r0 * n + c1] * fc
  const b = d[r1 * n + c0] * (1 - fc) + d[r1 * n + c1] * fc
  return a * (1 - fr) + b * fr
}

export function slopeAt(g: Grid, x: number, y: number): number {
  const h = g.cell
  const dx = (sampleGrid(g, x + h, y) - sampleGrid(g, x - h, y)) / (2 * h)
  const dy = (sampleGrid(g, x, y + h) - sampleGrid(g, x, y - h)) / (2 * h)
  return (Math.atan(Math.hypot(dx, dy)) * 180) / Math.PI
}

const mLon = (s: SceneInfo) => M_LAT * Math.cos(((s.origin.lat0 + s.size_m / 2 / M_LAT) * Math.PI) / 180)
export const xyToLonLat = (s: SceneInfo, x: number, y: number): [number, number] => [s.origin.lon0 + x / mLon(s), s.origin.lat0 + y / M_LAT]
export const lonLatToXY = (s: SceneInfo, lon: number, lat: number): [number, number] => [(lon - s.origin.lon0) * mLon(s), (lat - s.origin.lat0) * M_LAT]

let coordFormat: 'dd' | 'dms' = 'dd'
export const setCoordFormat = (f: 'dd' | 'dms') => { coordFormat = f }
function dms(v: number, pos: string, neg: string) {
  const a = Math.abs(v), d = Math.floor(a), m = Math.floor((a - d) * 60), s = ((a - d) * 60 - m) * 60
  return `${d}°${String(m).padStart(2, '0')}′${s.toFixed(1).padStart(4, '0')}″${v >= 0 ? pos : neg}`
}
export const fmtLat = (v: number) => (coordFormat === 'dms' ? dms(v, 'N', 'S') : `${Math.abs(v).toFixed(5)}°${v >= 0 ? 'N' : 'S'}`)
export const fmtLon = (v: number) => (coordFormat === 'dms' ? dms(v, 'E', 'W') : `${Math.abs(v).toFixed(5)}°${v >= 0 ? 'E' : 'W'}`)

export const fmt = (v: number | null | undefined, d = 1) => (v === null || v === undefined || Number.isNaN(v) ? '-' : v.toFixed(d))
export const fmtInt = (v: number) => Math.round(v).toLocaleString('en-US')
export const fmtArea = (m2: number) => (m2 >= 1e6 ? `${(m2 / 1e6).toFixed(2)} km²` : m2 >= 1e4 ? `${fmtInt(m2)} m² (${(m2 / 1e4).toFixed(2)} ha)` : `${fmtInt(m2)} m²`)
export const fmtLen = (m: number) => (m >= 1000 ? `${(m / 1000).toFixed(2)} km` : `${m.toFixed(1)} m`)

export const dist = (a: [number, number], b: [number, number]) => Math.hypot(b[0] - a[0], b[1] - a[1])
export function pointInPoly(x: number, y: number, poly: [number, number][]): boolean {
  let inside = false
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j]
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi + 1e-12) + xi) inside = !inside
  }
  return inside
}
export const buildingAt = (bs: Building[], x: number, y: number) => bs.find((b) => pointInPoly(x, y, b.footprint))
export function polyArea(p: [number, number][]) { let a = 0; for (let i = 0; i < p.length; i++) { const [x1, y1] = p[i], [x2, y2] = p[(i + 1) % p.length]; a += x1 * y2 - x2 * y1 } return Math.abs(a) / 2 }
export function polyPerimeter(p: [number, number][], closed = true) { let s = 0; for (let i = 0; i < p.length - (closed ? 0 : 1); i++) s += dist(p[i], p[(i + 1) % p.length]); return s }

export function legendGradient(stops: [number, string][], dir = 'to right') {
  return `linear-gradient(${dir}, ${stops.map(([t, c]) => `${c} ${(t * 100).toFixed(0)}%`).join(', ')})`
}
export function colorAt(stops: [number, string][], t: number): string {
  t = Math.max(0, Math.min(1, t))
  for (let i = 1; i < stops.length; i++) if (t <= stops[i][0]) {
    const [t0, c0] = stops[i - 1], [t1, c1] = stops[i], f = (t - t0) / (t1 - t0 || 1)
    const p = (c: string, k: number) => parseInt(c.slice(1 + k * 2, 3 + k * 2), 16)
    return '#' + [0, 1, 2].map((k) => Math.round(p(c0, k) * (1 - f) + p(c1, k) * f).toString(16).padStart(2, '0')).join('')
  }
  return stops[stops.length - 1][1]
}
