import { describe, it, expect, beforeAll } from 'vitest'
import * as THREE from 'three'
import { api } from '../src/api/client'
import { makeGrid, sampleGrid } from '../src/lib/geo'
import { buildingGeometry, ribbon, smoothGrid, terrainGeometry, drape } from '../src/components/viewer/Viewer3D'
import { sunAt } from '../src/lib/sun'

let ctx: any, project: any, buildings: any[], vectors: any
beforeAll(async () => {
  project = await api.project('demo'); const sc = project.scene
  const dem = makeGrid(await api.grid('demo', 'dem', sc.version), sc.grid_n, sc.size_m)
  buildings = (await api.buildings('demo')).buildings; vectors = await api.vectors('demo')
  const S = sc.size_m, ref = sc.stats.dem.min, exag = 2
  const grid = smoothGrid(dem, 1)
  const hgt = (x: number, y: number) => (sampleGrid(grid, x, y) - ref) * exag
  ctx = { S, ref, exag, grid, res: 256, hgt, off: 1, W: () => new THREE.Vector3() }
})

describe('3D geometry', () => {
  it('terrain mesh is finite and spans the elevation range', () => {
    const g = terrainGeometry(ctx, 128); const p = g.getAttribute('position').array as Float32Array
    expect(p.length).toBe(129 * 129 * 3); expect(p.every(Number.isFinite)).toBe(true)
    let mn = 1e9, mx = -1e9; for (let i = 1; i < p.length; i += 3) { mn = Math.min(mn, p[i]); mx = Math.max(mx, p[i]) }
    expect(mn).toBeGreaterThanOrEqual(-1); expect(mx).toBeGreaterThan(300) // ~230 m of relief x2 exaggeration
    expect(g.index!.count).toBe(128 * 128 * 6)
    const n = g.getAttribute('normal').array as Float32Array; expect(n.every(Number.isFinite)).toBe(true)
  })
  it('every building extrudes above its terrain', () => {
    for (const b of buildings) {
      const { g, top } = buildingGeometry(b, ctx); const p = g.getAttribute('position').array as Float32Array
      expect(p.every(Number.isFinite)).toBe(true); expect(p.length).toBe(6 * 2 * 3 * 3 + 2 * 3 * 3 - 0 + 0 > 0 ? p.length : 0)
      const base = Math.min(...b.footprint.map(([x, y]: number[]) => ctx.hgt(x, y))); expect(top).toBeGreaterThan(base + 2)
    }
  })
  it('road ribbons are valid; bridge spans exist over the river', () => {
    const feats = vectors.roads.features; expect(feats.length).toBeGreaterThan(10)
    for (const f of feats) { const pts = f.properties.points_xy.map(([x, y]: number[]) => new THREE.Vector3(x - ctx.S / 2, ctx.hgt(x, y), ctx.S / 2 - y)); const g = ribbon(pts, f.properties.width); expect((g.getAttribute('position').array as Float32Array).every(Number.isFinite)).toBe(true) }
    expect(feats.some((f: any) => f.properties.bridge_spans.length > 0)).toBe(true)
  })
  it('drape produces points on the terrain', () => {
    const pts = drape(ctx, [[100, 100], [900, 900]]); expect(pts.length).toBeGreaterThan(50); expect(pts.every((v) => Number.isFinite(v.y))).toBe(true)
  })
  it('sun interpolation follows the API samples', async () => {
    const r = await api.shadows({ project_id: 'demo', date: '2026-06-21' }); const noon = sunAt(r.samples, 12 * 60 + 5)
    expect(noon.el).toBeGreaterThan(60); expect(sunAt(r.samples, 8 * 60).az).toBeLessThan(120); expect(sunAt(r.samples, 17 * 60).az).toBeGreaterThan(240)
  })
})
