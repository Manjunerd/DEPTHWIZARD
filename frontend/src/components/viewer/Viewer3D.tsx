import { createContext, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { Canvas, ThreeEvent, useFrame, useThree } from '@react-three/fiber'
import { Html, Line, OrbitControls } from '@react-three/drei'
import * as THREE from 'three'
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, ChevronsDown, ChevronsUp, Maximize2, RotateCcw, Zap } from 'lucide-react'
import { url } from '../../api/client'
import type { Building, GCP, Measurement } from '../../api/types'
import { LAYER_FOR_MODE, useApp } from '../../store/useApp'
import { Grid, colorAt, fmt, fmtArea, fmtLen, makeGrid, sampleGrid } from '../../lib/geo'
import { FlightKey, captureRegistry, flightInput } from '../../lib/flight'
import { sunAt } from '../../lib/sun'
import { LegendBar, Segmented, cx } from '../ui'

export interface Ctx { S: number; ref: number; exag: number; grid: Grid; res: number; hgt: (x: number, y: number) => number; W: (x: number, y: number, y3?: number) => THREE.Vector3; off: number }
const C = createContext<Ctx>(null as any)
const useC = () => useContext(C)

export function smoothGrid(g: Grid, passes: number): Grid {
  if (!passes) return g
  let a = g.data, n = g.n
  for (let p = 0; p < passes; p++) {
    const b = new Float32Array(a.length)
    for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) {
      let s = 0, k = 0
      for (let dr = -1; dr <= 1; dr++) for (let dc = -1; dc <= 1; dc++) { const rr = r + dr, cc = c + dc; if (rr >= 0 && rr < n && cc >= 0 && cc < n) { s += a[rr * n + cc]; k++ } }
      b[r * n + c] = s / k
    }
    a = b
  }
  return makeGrid(a, g.n, g.size)
}

function useLayerTexture(src: string | null, gray = false) {
  const [tex, setTex] = useState<THREE.Texture | null>(null)
  useEffect(() => {
    if (!src) { setTex(null); return }
    let dead = false
    new THREE.TextureLoader().load(src, (t) => {
      if (dead) { t.dispose(); return }
      let out: THREE.Texture = t
      if (gray) {
        const im = t.image as HTMLImageElement, cv = document.createElement('canvas'); cv.width = im.width; cv.height = im.height
        const g = cv.getContext('2d')!; g.drawImage(im, 0, 0); const d = g.getImageData(0, 0, cv.width, cv.height), p = d.data
        for (let i = 0; i < p.length; i += 4) { const l = 0.299 * p[i] + 0.587 * p[i + 1] + 0.114 * p[i + 2]; p[i] = p[i + 1] = p[i + 2] = l }
        g.putImageData(d, 0, 0); out = new THREE.CanvasTexture(cv)
      }
      out.colorSpace = THREE.SRGBColorSpace; out.anisotropy = 8; out.needsUpdate = true
      setTex((old) => { old?.dispose(); return out })
    })
    return () => { dead = true }
  }, [src, gray])
  return tex
}

export function terrainGeometry(ctx: Ctx, res: number) {
  const { S, grid, ref, exag } = ctx, n = res + 1
  const pos = new Float32Array(n * n * 3), uv = new Float32Array(n * n * 2)
  for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) {
    const x = (i / res) * S, y = (1 - j / res) * S, k = j * n + i
    pos[k * 3] = x - S / 2; pos[k * 3 + 1] = (sampleGrid(grid, x, y) - ref) * exag; pos[k * 3 + 2] = S / 2 - y
    uv[k * 2] = i / res; uv[k * 2 + 1] = 1 - j / res
  }
  const idx = new Uint32Array(res * res * 6); let q = 0
  for (let j = 0; j < res; j++) for (let i = 0; i < res; i++) { const a = j * n + i, b = a + 1, c = a + n, d = c + 1; idx[q++] = a; idx[q++] = c; idx[q++] = b; idx[q++] = b; idx[q++] = c; idx[q++] = d }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.BufferAttribute(uv, 2)); g.setIndex(new THREE.BufferAttribute(idx, 1)); g.computeVertexNormals(); return g
}

/** The ground surface. `key` forces a NEW material whenever the texture appears or changes: Three.js bakes "has a map" into the
 *  compiled shader and (r169) does not notice a map being added to an already-rendered material, so without this the photo is
 *  never sampled and the terrain renders as flat white. Tested in tests/r3f.test.tsx. */
export function TerrainSurface({ geometry, tex }: { geometry: THREE.BufferGeometry; tex: THREE.Texture | null }) {
  return (
    <mesh geometry={geometry} receiveShadow castShadow raycast={() => null}>
      <meshStandardMaterial key={tex ? tex.uuid : 'untextured'} map={tex ?? undefined} color={tex ? '#ffffff' : '#6b7a66'} roughness={0.96} metalness={0} />
    </mesh>
  )
}

function Terrain() {
  const ctx = useC(); const s = useApp(); const scene = s.scene!
  const tx = s.terrain
  const mode = tx.texture === 'auto' ? LAYER_FOR_MODE[s.viewMode] : tx.texture === 'grayscale' ? 'rgb' : tx.texture
  const src = url(mode === 'rgb' ? scene.urls.rgb : scene.urls[mode])
  const tex = useLayerTexture(src, tx.texture === 'grayscale')
  const geo = useMemo(() => terrainGeometry(ctx, ctx.res), [ctx])
  const proxy = useMemo(() => terrainGeometry(ctx, 128), [ctx])
  useEffect(() => () => geo.dispose(), [geo])
  const onClick = (e: ThreeEvent<MouseEvent>) => { if (e.delta > 4) return; e.stopPropagation(); useApp.getState().mapClick(e.point.x + ctx.S / 2, ctx.S / 2 - e.point.z) }
  const lastMove = useRef(0)
  const onMove = (e: ThreeEvent<PointerEvent>) => { const t = performance.now(); if (t - lastMove.current < 60) return; lastMove.current = t; useApp.getState().set({ hover: { x: e.point.x + ctx.S / 2, y: ctx.S / 2 - e.point.z, source: '3d' } }) }
  return (
    <>
      <TerrainSurface geometry={geo} tex={tex} />
      <mesh geometry={proxy} onClick={onClick} onPointerMove={onMove} onPointerLeave={() => useApp.getState().hover?.source === '3d' && useApp.getState().set({ hover: null })}>
        <meshBasicMaterial visible={false} />
      </mesh>
    </>
  )
}

const ROOF: Record<string, string> = { residential: '#b98466', commercial: '#c9c9c2', industrial: '#8f979d', institutional: '#c9ae86' }
export function buildingGeometry(b: Building, ctx: Ctx) {
  const { S, ref, exag, hgt } = ctx
  const base = Math.min(...b.footprint.map(([x, y]) => hgt(x, y))) - 2
  const maxG = Math.max(...b.footprint.map(([x, y]) => hgt(x, y)))
  const top = Math.max((b.roof_elevation - ref) * exag, maxG + 2 * Math.min(exag, 1.5))
  const P = b.footprint.map(([x, y]) => [x - S / 2, S / 2 - y] as [number, number])
  const v: number[] = []
  const tri = (a: number[], b2: number[], c: number[]) => v.push(...a, ...b2, ...c)
  const lo = P.map(([x, z]) => [x, base, z]), hi = P.map(([x, z]) => [x, top, z])
  const m = P.length
  for (let i = 0; i < m; i++) { const j = (i + 1) % m; tri(lo[i], lo[j], hi[j]); tri(lo[i], hi[j], hi[i]) }
  for (let i = 1; i < m - 1; i++) tri(hi[0], hi[i], hi[i + 1])
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(v, 3)); g.computeVertexNormals(); g.computeBoundingSphere(); return { g, top }
}

function Buildings3D() {
  const ctx = useC(); const s = useApp()
  const { buildings, selection, viewMode, scene } = s
  const items = useMemo(() => buildings.map((b) => ({ b, ...buildingGeometry(b, ctx) })), [buildings, ctx])
  useEffect(() => () => items.forEach((i) => i.g.dispose()), [items])
  const [hoverId, setHoverId] = useState<string | null>(null)
  const hl = scene?.legends.height
  return (
    <group>
      {items.map(({ b, g, top }) => {
        const sel = selection.buildingId === b.id
        const color = viewMode === 'buildings' && hl ? colorAt(hl.stops, b.height / 36) : ROOF[b.type] ?? '#bbb'
        return (
          <group key={b.id}>
            <mesh geometry={g} castShadow receiveShadow
              onClick={(e) => { if (e.delta > 4) return; e.stopPropagation(); const st = useApp.getState(); if (st.tool === 'select') st.selectBuilding(b.id); else st.mapClick(e.point.x + ctx.S / 2, ctx.S / 2 - e.point.z) }}
              onPointerOver={(e) => { e.stopPropagation(); setHoverId(b.id); document.body.style.cursor = 'pointer' }} onPointerOut={() => { setHoverId(null); document.body.style.cursor = '' }}>
              <meshStandardMaterial color={color} roughness={0.75} metalness={0.05} side={THREE.DoubleSide} emissive={sel ? '#e0a84a' : hoverId === b.id ? '#5a6f80' : '#000000'} emissiveIntensity={sel ? 0.55 : 0.4} />
            </mesh>
            {(s.terrain.labels || sel) && <Html position={[b.centroid[0] - ctx.S / 2, top + 6, ctx.S / 2 - b.centroid[1]]} center zIndexRange={[5, 0]} style={{ pointerEvents: 'none' }}><div className="text-[11px] font-semibold px-1 rounded bg-ink/80 border border-ink-line text-fg whitespace-nowrap">{b.id}{sel ? ` · ${b.height.toFixed(1)} m` : ''}</div></Html>}
          </group>
        )
      })}
    </group>
  )
}

const ROAD_COL: Record<string, string> = { highway: '#43464c', primary: '#4d5056', secondary: '#585b61', street: '#75726b', track: '#9a7f5c' }
export function ribbon(pts: THREE.Vector3[], width: number) {
  const n = pts.length, pos = new Float32Array(n * 6), nor = new Float32Array(n * 6), idx: number[] = []
  for (let i = 0; i < n; i++) {
    const a = pts[Math.max(i - 1, 0)], b = pts[Math.min(i + 1, n - 1)]; let tx = b.x - a.x, tz = b.z - a.z; const l = Math.hypot(tx, tz) || 1; tx /= l; tz /= l
    const nx = -tz * width / 2, nz = tx * width / 2, p = pts[i]
    pos.set([p.x + nx, p.y, p.z + nz, p.x - nx, p.y, p.z - nz], i * 6); nor.set([0, 1, 0, 0, 1, 0], i * 6)
    if (i < n - 1) { const k = i * 2; idx.push(k, k + 1, k + 2, k + 1, k + 3, k + 2) }
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.BufferAttribute(nor, 3)); g.setIndex(idx); return g
}

function Roads3D() {
  const ctx = useC(); const vectors = useApp((s) => s.vectors)
  const roads = useMemo(() => {
    const out: { id: string; g: THREE.BufferGeometry; color: string }[] = []
    for (const f of vectors?.roads?.features ?? []) {
      const p = f.properties, pts: [number, number][] = p.points_xy
      const s: number[] = [0]; for (let i = 1; i < pts.length; i++) s.push(s[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
      const yy = pts.map(([x, y]) => ctx.hgt(x, y) + ctx.off)
      for (const [a, b] of p.bridge_spans ?? []) {
        const at = (t: number) => { const k = Math.max(0, Math.min(pts.length - 1, s.findIndex((v) => v >= t))); return yy[k] }
        const ha = at(a), hb = at(b)
        for (let i = 0; i < pts.length; i++) if (s[i] >= a && s[i] <= b) yy[i] = ha + (hb - ha) * ((s[i] - a) / (b - a || 1)) + 1.6
      }
      out.push({ id: p.id, g: ribbon(pts.map(([x, y], i) => new THREE.Vector3(x - ctx.S / 2, yy[i], ctx.S / 2 - y)), Math.max(p.width * 1.15, 3.5)), color: ROAD_COL[p.class] ?? '#666' })
    }
    return out
  }, [vectors, ctx])
  useEffect(() => () => roads.forEach((r) => r.g.dispose()), [roads])
  return <group>{roads.map((r) => <mesh key={r.id} geometry={r.g} receiveShadow><meshStandardMaterial color={r.color} roughness={0.95} polygonOffset polygonOffsetFactor={-2} polygonOffsetUnits={-2} side={THREE.DoubleSide} /></mesh>)}</group>
}

function Water3D() {
  const ctx = useC(); const vectors = useApp((s) => s.vectors)
  const geos = useMemo(() => (vectors?.water?.features ?? []).map((f: any) => {
    const pts: [number, number][] = f.properties.points_xy, lv: number[] = f.properties.level_m
    return ribbon(pts.map(([x, y], i) => new THREE.Vector3(x - ctx.S / 2, (lv[i] - ctx.ref) * ctx.exag + 0.3, ctx.S / 2 - y)), f.properties.width_m)
  }), [vectors, ctx])
  return <>{geos.map((g: THREE.BufferGeometry, i: number) => <mesh key={i} geometry={g} receiveShadow><meshStandardMaterial color="#2f6f86" roughness={0.18} metalness={0.25} transparent opacity={0.88} side={THREE.DoubleSide} /></mesh>)}</>
}

function Trees3D() {
  const ctx = useC(); const trees = useApp((s) => s.vectors?.trees) ?? []
  const cone = useRef<THREE.InstancedMesh>(null), ball = useRef<THREE.InstancedMesh>(null)
  const conif = useMemo(() => trees.filter((t) => t.kind === 'conifer'), [trees]), broad = useMemo(() => trees.filter((t) => t.kind !== 'conifer'), [trees])
  useEffect(() => {
    const m = new THREE.Matrix4(), col = new THREE.Color()
    const fill = (mesh: THREE.InstancedMesh | null, list: typeof trees, cone: boolean) => {
      if (!mesh) return
      list.forEach((t, i) => {
        const g = ctx.hgt(t.x, t.y), h = t.h * ctx.exag
        m.compose(new THREE.Vector3(t.x - ctx.S / 2, g + (cone ? h * 0.5 : h * 0.62), ctx.S / 2 - t.y), new THREE.Quaternion(), new THREE.Vector3(t.r, cone ? h * 0.5 : h * 0.4, t.r))
        mesh.setMatrixAt(i, m); mesh.setColorAt(i, col.setHSL(0.30 + (i % 7) * 0.006, 0.38, 0.2 + (i % 5) * 0.02))
      })
      mesh.count = list.length; mesh.instanceMatrix.needsUpdate = true; if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true
    }
    fill(cone.current, conif, true); fill(ball.current, broad, false)
  }, [conif, broad, ctx])
  return (
    <>
      <instancedMesh ref={cone} args={[undefined, undefined, Math.max(conif.length, 1)]} castShadow receiveShadow raycast={() => null}><coneGeometry args={[1, 2, 7]} /><meshStandardMaterial roughness={1} /></instancedMesh>
      <instancedMesh ref={ball} args={[undefined, undefined, Math.max(broad.length, 1)]} castShadow receiveShadow raycast={() => null}><icosahedronGeometry args={[1, 1]} /><meshStandardMaterial roughness={1} flatShading /></instancedMesh>
    </>
  )
}

function Contours3D() {
  const ctx = useC(); const contours = useApp((s) => s.contours); const labels = useApp((s) => s.terrain.labels)
  const { idx, reg } = useMemo(() => {
    const a: number[] = [], b: number[] = []
    for (const lv of contours?.levels ?? []) {
      const y = (lv.elevation - ctx.ref) * ctx.exag + ctx.off * 1.6, tgt = lv.index ? a : b
      for (const ln of lv.lines) for (let i = 0; i < ln.length - 1; i++) tgt.push(ln[i][0] - ctx.S / 2, y, ctx.S / 2 - ln[i][1], ln[i + 1][0] - ctx.S / 2, y, ctx.S / 2 - ln[i + 1][1])
    }
    const mk = (arr: number[]) => { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(arr, 3)); return g }
    return { idx: mk(a), reg: mk(b) }
  }, [contours, ctx])
  return (
    <group>
      <lineSegments geometry={reg} raycast={() => null}><lineBasicMaterial color="#ffffff" transparent opacity={0.55} /></lineSegments>
      <lineSegments geometry={idx} raycast={() => null}><lineBasicMaterial color="#f0c878" transparent opacity={0.95} /></lineSegments>
      {labels && contours?.labels.map((l, i) => <Html key={i} position={[l.x - ctx.S / 2, (l.elevation - ctx.ref) * ctx.exag + 10, ctx.S / 2 - l.y]} center zIndexRange={[4, 0]} style={{ pointerEvents: 'none' }}><span className="text-[10px] font-semibold text-[#f0c878] px-1 bg-ink/70 rounded">{l.elevation.toFixed(0)} m</span></Html>)}
    </group>
  )
}

export function drape(ctx: Ctx, pts: [number, number][], closed = false, lift = 2) {
  const out: THREE.Vector3[] = []; const list = closed ? [...pts, pts[0]] : pts
  for (let i = 0; i < list.length - 1; i++) {
    const [x0, y0] = list[i], [x1, y1] = list[i + 1], n = Math.max(2, Math.ceil(Math.hypot(x1 - x0, y1 - y0) / 10))
    for (let k = 0; k < n; k++) { const t = k / n, x = x0 + (x1 - x0) * t, y = y0 + (y1 - y0) * t; out.push(new THREE.Vector3(x - ctx.S / 2, ctx.hgt(x, y) + lift + ctx.off, ctx.S / 2 - y)) }
  }
  const [lx, ly] = list[list.length - 1]; out.push(new THREE.Vector3(lx - ctx.S / 2, ctx.hgt(lx, ly) + lift + ctx.off, ctx.S / 2 - ly)); return out
}
const T3 = (vs: THREE.Vector3[]): [number, number, number][] => vs.map((v) => [v.x, v.y, v.z])
const Tag = ({ children, tone = 'amber' }: { children: React.ReactNode; tone?: 'amber' | 'steel' | 'ok' }) => <div className={cx('text-[11px] font-semibold px-1.5 py-0.5 rounded border whitespace-nowrap bg-ink/85', tone === 'amber' ? 'text-amber border-amber/60' : tone === 'ok' ? 'text-ok border-ok/60' : 'text-steel-strong border-steel/60')}>{children}</div>

function MeasurementLine({ m }: { m: Measurement }) {
  const ctx = useC(); const dsm = useApp((s) => s.dsm)!, dem = useApp((s) => s.dem)!
  const r = m.result, pts = m.points_xy
  const txt = m.type === 'distance' ? fmtLen(r.distance_m) : m.type === 'area' ? fmtArea(r.area_m2) : m.type === 'height' ? `${fmt(r.height_m)} m` : `${fmt(r.elevation)} m`
  const P = (x: number, y: number, e?: number) => new THREE.Vector3(x - ctx.S / 2, e !== undefined ? (e - ctx.ref) * ctx.exag + 1 : ctx.hgt(x, y) + 2 + ctx.off, ctx.S / 2 - y)
  if (m.type === 'height') {
    const g = P(pts[0][0], pts[0][1], sampleGrid(dem, pts[0][0], pts[0][1])), t = P(pts[1][0], pts[1][1], sampleGrid(dsm, pts[1][0], pts[1][1]))
    const c = g.clone().lerp(t, 0.5)
    return <group><Line points={T3([g, t])} color="#9cc3de" lineWidth={2.5} dashed dashSize={4} gapSize={2} /><mesh position={g}><sphereGeometry args={[2.4]} /><meshBasicMaterial color="#9cc3de" /></mesh><mesh position={t}><sphereGeometry args={[2.4]} /><meshBasicMaterial color="#9cc3de" /></mesh><Html position={c} center zIndexRange={[6, 0]} style={{ pointerEvents: 'none' }}><Tag tone="steel">{txt}</Tag></Html></group>
  }
  const line = m.type === 'point' ? [] : drape(ctx, pts as [number, number][], m.type === 'area')
  const mid = m.type === 'point' ? P(pts[0][0], pts[0][1]) : line[Math.floor(line.length / 2)]
  return (
    <group>
      {line.length > 1 && <Line points={T3(line)} color="#e0a84a" lineWidth={2.5} />}
      {pts.map(([x, y], i) => <mesh key={i} position={P(x, y)}><sphereGeometry args={[2.6]} /><meshBasicMaterial color="#e0a84a" /></mesh>)}
      <Html position={mid.clone().add(new THREE.Vector3(0, 8, 0))} center zIndexRange={[6, 0]} style={{ pointerEvents: 'none' }}><Tag>{txt}</Tag></Html>
    </group>
  )
}

function Markers3D() {
  const ctx = useC(); const s = useApp(); const { selection, gcps, measurements, draft, hover, overlays } = s
  const pin = (x: number, y: number, h = 60) => new THREE.Vector3(x - ctx.S / 2, ctx.hgt(x, y) + h / 2, ctx.S / 2 - y)
  return (
    <group>
      {selection.point && (
        <group position={pin(selection.point.x, selection.point.y, 0)}>
          <mesh position={[0, 30, 0]} raycast={() => null}><cylinderGeometry args={[0.9, 0.9, 60, 8]} /><meshBasicMaterial color="#e0a84a" /></mesh>
          <mesh position={[0, 62, 0]} raycast={() => null}><sphereGeometry args={[4.5, 16, 12]} /><meshBasicMaterial color="#e0a84a" /></mesh>
          <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 1.2, 0]} raycast={() => null}><ringGeometry args={[7, 9, 32]} /><meshBasicMaterial color="#e0a84a" side={THREE.DoubleSide} depthTest={false} transparent opacity={0.9} /></mesh>
        </group>
      )}
      {hover && hover.source === '2d' && <mesh position={pin(hover.x, hover.y, 0).add(new THREE.Vector3(0, 2 + ctx.off, 0))} rotation={[-Math.PI / 2, 0, 0]} raycast={() => null}><ringGeometry args={[6, 8, 24]} /><meshBasicMaterial color="#9cc3de" side={THREE.DoubleSide} depthTest={false} transparent opacity={0.9} /></mesh>}
      {overlays.gcps && gcps.map((g: GCP) => (
        <group key={g.id} position={[g.x - ctx.S / 2, ctx.hgt(g.x, g.y), ctx.S / 2 - g.y]}>
          <mesh position={[0, 14, 0]} raycast={() => null}><octahedronGeometry args={[5]} /><meshBasicMaterial color={g.enabled === false ? '#4e6a58' : '#7fd0a0'} /></mesh>
          <Line points={[[0, 0, 0], [0, 9, 0]]} color="#7fd0a0" lineWidth={1.5} />
          <Html position={[0, 26, 0]} center zIndexRange={[6, 0]} style={{ pointerEvents: 'none' }}><Tag tone="ok">{g.label}</Tag></Html>
        </group>
      ))}
      {overlays.measurements && measurements.map((m) => <MeasurementLine key={m.id} m={m} />)}
      {draft.length > 0 && (
        <group>
          {draft.length > 1 && <Line points={T3(drape(ctx, draft, false))} color="#f5d08a" lineWidth={2} dashed dashSize={5} gapSize={3} />}
          {draft.map(([x, y], i) => <mesh key={i} position={[x - ctx.S / 2, ctx.hgt(x, y) + 3 + ctx.off, ctx.S / 2 - y]}><sphereGeometry args={[3]} /><meshBasicMaterial color="#f5d08a" /></mesh>)}
        </group>
      )}
    </group>
  )
}

function ViewBillboards() {
  const ctx = useC(); const scene = useApp((s) => s.scene)!
  const top = (scene.stats.dem.max - ctx.ref) * ctx.exag + 140
  const spots: Record<string, { p: [number, number, number]; r: number }> = {
    North: { p: [0, top, -ctx.S / 2 - 280], r: 0 }, South: { p: [0, top, ctx.S / 2 + 280], r: Math.PI }, East: { p: [ctx.S / 2 + 280, top, 0], r: -Math.PI / 2 }, West: { p: [-ctx.S / 2 - 280, top, 0], r: Math.PI / 2 },
  }
  return <>{scene.additional_views.filter((v) => spots[v.direction]).map((v) => <Billboard key={v.id} view={v} spot={spots[v.direction]} />)}</>
}
function Billboard({ view, spot }: { view: { id: string; url: string; direction: string }; spot: { p: [number, number, number]; r: number } }) {
  const tex = useLayerTexture(url(view.url)); const aspect = tex?.image ? (tex.image as any).width / (tex.image as any).height : 1.6; const w = 460, h = w / aspect
  return (
    <group position={spot.p} rotation={[0, spot.r, 0]}>
      <mesh position={[0, 0, -1]} raycast={() => null}><planeGeometry args={[w + 14, h + 14]} /><meshBasicMaterial color="#14161a" /></mesh>
      <mesh raycast={() => null}><planeGeometry args={[w, h]} /><meshBasicMaterial key={tex ? tex.uuid : 'untextured'} map={tex ?? undefined} color={tex ? '#fff' : '#333'} toneMapped={false} /></mesh>
      <Html position={[0, -h / 2 - 22, 0]} center zIndexRange={[4, 0]} style={{ pointerEvents: 'none' }}><Tag tone="steel">Supplementary view · from {view.direction}</Tag></Html>
    </group>
  )
}

function SunLight() {
  const S = useC().S; const sun = useApp((s) => s.sun); const shadows = useApp((s) => s.terrain.shadows)
  const light = useRef<THREE.DirectionalLight>(null)
  const { az, el } = sunAt(sun.samples, sun.minutes)
  const rad = (d: number) => (d * Math.PI) / 180
  const dir = new THREE.Vector3(Math.sin(rad(az)) * Math.cos(rad(el)), Math.sin(rad(el)), -Math.cos(rad(az)) * Math.cos(rad(el)))
  const day = Math.max(0, Math.min(1, el / 14)), warm = Math.max(0, Math.min(1, 1 - el / 30))
  const bg = new THREE.Color('#0e1116').lerp(new THREE.Color('#2f3a46'), day).lerp(new THREE.Color('#463d45'), warm * day * 0.5)
  useEffect(() => {
    const l = light.current; if (!l) return
    const c = l.shadow.camera as THREE.OrthographicCamera; const r = S * 0.78; c.left = -r; c.right = r; c.top = r; c.bottom = -r; c.near = 10; c.far = S * 4; c.updateProjectionMatrix()
    l.shadow.mapSize.set(4096, 4096); l.shadow.bias = -0.0004; l.shadow.normalBias = 1.5
  }, [S])
  useEffect(() => { const l = light.current; if (l) (l.shadow as any).intensity = sun.shadowIntensity }, [sun.shadowIntensity])
  const supportsShadowIntensity = true
  const ambient = 0.28 + 0.42 * day + (supportsShadowIntensity ? 0 : (1 - sun.shadowIntensity) * 0.4)
  return (
    <>
      <color attach="background" args={[bg.getStyle()]} />
      <fog attach="fog" args={[bg.getStyle(), S * 2, S * 8]} />
      <hemisphereLight args={['#dbe6f2', '#5a5548', ambient]} />
      <directionalLight ref={light} position={dir.clone().multiplyScalar(S * 1.6)} intensity={sun.intensity * 3.4 * day} color={new THREE.Color('#fff4e0').lerp(new THREE.Color('#ffb46e'), warm * 0.7)} castShadow={shadows && el > 0} />
    </>
  )
}

function CameraRig({ ctx }: { ctx: Ctx }) {
  const { camera } = useThree(); const controls = useRef<any>(null)
  const nav = useApp((s) => s.nav); const sceneId = useApp((s) => s.scene?.id)
  const anim = useRef<{ t: number; fp: THREE.Vector3; ft: THREE.Vector3; tp: THREE.Vector3; tt: THREE.Vector3 } | null>(null)
  const pose0 = useMemo(() => ({ pos: new THREE.Vector3(ctx.S * 0.12, ctx.S * 0.62, ctx.S * 0.78), tgt: new THREE.Vector3(0, (useApp.getState().scene!.stats.dem.mean - ctx.ref) * ctx.exag * 0.8, 0) }), [ctx.S, ctx.exag, ctx.ref])
  const fly = (pos: THREE.Vector3, tgt: THREE.Vector3) => {
    const st = useApp.getState()
    if (st.nav !== 'orbit' || !controls.current) { camera.position.copy(pos); camera.lookAt(tgt); if (st.nav === 'firstPerson') camera.position.y = ctx.hgt(pos.x + ctx.S / 2, ctx.S / 2 - pos.z) + 1.7; return }
    anim.current = { t: 0, fp: camera.position.clone(), ft: controls.current.target.clone(), tp: pos, tt: tgt }
  }
  useEffect(() => { camera.position.copy(pose0.pos); controls.current?.target.copy(pose0.tgt); camera.lookAt(pose0.tgt); controls.current?.update() }, [sceneId]) // eslint-disable-line
  const req = useApp((s) => s.focusReq)
  useEffect(() => {
    if (!req) return; const st = useApp.getState(); const dirv = new THREE.Vector3(0.2, 0.72, 0.66).normalize()
    const at = (x: number, y: number, d: number, up = 0) => { const t = new THREE.Vector3(x - ctx.S / 2, ctx.hgt(x, y) + up, ctx.S / 2 - y); fly(t.clone().add(dirv.clone().multiplyScalar(d)), t) }
    if (req.kind === 'scene' || req.kind === 'reset') return fly(pose0.pos.clone(), pose0.tgt.clone())
    if (req.kind === 'region' && req.bbox) { const [x0, y0, x1, y1] = req.bbox; return at((x0 + x1) / 2, (y0 + y1) / 2, Math.max(x1 - x0, y1 - y0) * 1.15 + 200) }
    if (req.kind === 'building') { const b = st.buildings.find((q) => q.id === (req.id ?? st.selection.buildingId)); if (b) return at(b.centroid[0], b.centroid[1], 190, (b.roof_elevation - b.ground_elevation) * ctx.exag * 0.4) }
    if (req.kind === 'selection' && st.selection.point) { const b = st.buildings.find((q) => q.id === st.selection.buildingId); return at(st.selection.point.x, st.selection.point.y, b ? 190 : 380) }
    if (req.kind === 'coords' && req.x !== undefined && req.y !== undefined) return at(req.x, req.y, 420)
  }, [req]) // eslint-disable-line
  useFrame((_, dt) => {
    const a = anim.current; if (!a || !controls.current) return
    a.t = Math.min(1, a.t + dt / 0.9); const e = a.t < 0.5 ? 2 * a.t * a.t : 1 - Math.pow(-2 * a.t + 2, 2) / 2
    camera.position.lerpVectors(a.fp, a.tp, e); controls.current.target.lerpVectors(a.ft, a.tt, e); controls.current.update(); if (a.t >= 1) anim.current = null
  })
  return <OrbitControls ref={controls} makeDefault enabled={nav === 'orbit'} maxPolarAngle={Math.PI * 0.495} minDistance={15} maxDistance={ctx.S * 4} enableDamping dampingFactor={0.12} />
}

function Flyer({ ctx }: { ctx: Ctx }) {
  const { camera } = useThree(); const nav = useApp((s) => s.nav)
  const st = useRef({ yaw: 0, pitch: -0.25, last: 0, speed: 0 })
  useEffect(() => {
    if (nav === 'orbit') return
    const d = new THREE.Vector3(); camera.getWorldDirection(d); st.current.yaw = Math.atan2(-d.x, -d.z); st.current.pitch = Math.max(-1.2, Math.min(1.2, Math.asin(d.y)))
    camera.rotation.order = 'YXZ'; camera.rotation.set(st.current.pitch, st.current.yaw, 0)
    const map: Record<string, FlightKey> = { w: 'forward', s: 'back', a: 'left', d: 'right', q: 'down', e: 'up', arrowleft: 'yawL', arrowright: 'yawR', arrowup: 'pitchU', arrowdown: 'pitchD' }
    const key = (down: boolean) => (e: KeyboardEvent) => {
      const t = e.target as HTMLElement; if (t && /INPUT|TEXTAREA|SELECT/.test(t.tagName)) return
      const k = e.key.toLowerCase(); if (k === 'shift') flightInput.fast = down
      else if (map[k]) { flightInput[map[k]] = down; if (k.startsWith('arrow')) e.preventDefault() }
    }
    const dn = key(true), up = key(false); window.addEventListener('keydown', dn); window.addEventListener('keyup', up)
    return () => { window.removeEventListener('keydown', dn); window.removeEventListener('keyup', up); (Object.keys(flightInput) as FlightKey[]).forEach((k) => (flightInput[k] = false)); camera.rotation.order = 'XYZ' }
  }, [nav]) // eslint-disable-line
  useFrame((_, dtRaw) => {
    if (nav === 'orbit') return
    const dt = Math.min(dtRaw, 0.05), f = flightInput, s = st.current, fp = nav === 'firstPerson'
    s.yaw += ((f.yawL ? 1 : 0) - (f.yawR ? 1 : 0)) * 1.3 * dt; s.pitch = Math.max(-1.3, Math.min(1.3, s.pitch + ((f.pitchU ? 1 : 0) - (f.pitchD ? 1 : 0)) * 0.9 * dt))
    const base = fp ? 7 : 70, spd = base * (f.fast ? 3.2 : 1)
    const fwd = (f.forward ? 1 : 0) - (f.back ? 1 : 0), side = (f.right ? 1 : 0) - (f.left ? 1 : 0)
    const p = camera.position, sy = Math.sin(s.yaw), cy = Math.cos(s.yaw)
    const mx = (-sy * fwd + cy * side) * spd * dt, mz = (-cy * fwd - sy * side) * spd * dt
    p.x = Math.max(-ctx.S * 0.62, Math.min(ctx.S * 0.62, p.x + mx)); p.z = Math.max(-ctx.S * 0.62, Math.min(ctx.S * 0.62, p.z + mz))
    const ground = ctx.hgt(p.x + ctx.S / 2, ctx.S / 2 - p.z)
    if (fp) p.y += (ground + 1.7 - p.y) * Math.min(1, dt * 12)
    else { p.y += ((f.up ? 1 : 0) - (f.down ? 1 : 0)) * spd * 0.7 * dt; p.y = Math.max(p.y, ground + 4) }
    camera.rotation.set(s.pitch, s.yaw, 0)
    s.speed = Math.hypot(mx, mz) / Math.max(dt, 1e-4) + (fp ? 0 : Math.abs((f.up ? 1 : 0) - (f.down ? 1 : 0)) * spd * 0.7)
    const now = performance.now()
    if (now - s.last > 120) { s.last = now; useApp.getState().set({ flight: { alt: p.y / ctx.exag + ctx.ref, agl: (p.y - ground) / ctx.exag, speed: s.speed, heading: ((360 - (s.yaw * 180) / Math.PI) % 360 + 360) % 360 } }) }
  })
  return null
}

function CaptureBinder() {
  const { gl, scene, camera } = useThree()
  useEffect(() => { captureRegistry['3d'] = () => { gl.render(scene, camera); return gl.domElement.toDataURL('image/png') }; return () => { delete captureRegistry['3d'] } }, [gl, scene, camera])
  return null
}

export function Content() {
  const s = useApp(); const { dem, dsm, scene, terrain: t } = s
  const src = t.source === 'dsm' ? dsm : dem
  const grid = useMemo(() => (src ? smoothGrid(src, t.smooth) : null), [src, t.smooth])
  const ctx = useMemo<Ctx | null>(() => {
    if (!grid || !scene || !dem) return null
    const ref = scene.stats.dem.min, S = scene.size_m, exag = t.exag, off = 0.5 + (S / t.meshRes) * 0.05
    const hgt = (x: number, y: number) => (sampleGrid(grid, x, y) - ref) * exag
    return { S, ref, exag, grid, res: t.meshRes, hgt, W: (x, y, y3) => new THREE.Vector3(x - S / 2, y3 ?? hgt(x, y), S / 2 - y), off }
  }, [grid, scene, dem, t.exag, t.meshRes])
  if (!ctx) return null
  const surface = t.source === 'dem'
  return (
    <C.Provider value={ctx}>
      <SunLight />
      <Terrain />
      {surface && t.buildings && <Buildings3D />}
      {t.roads && <Roads3D />}
      {t.water && <Water3D />}
      {surface && t.trees && <Trees3D />}
      {t.contours && <Contours3D />}
      <Markers3D />
      {t.views && <ViewBillboards />}
      <CameraRig ctx={ctx} />
      <Flyer ctx={ctx} />
      <CaptureBinder />
    </C.Provider>
  )
}

const Pad = ({ k, children, label }: { k: FlightKey; children: React.ReactNode; label: string }) => (
  <button aria-label={label} title={label} className="w-9 h-9 flex items-center justify-center rounded bg-ink/85 border border-ink-line hover:bg-ink-raised active:bg-steel/30 touch-none select-none"
    onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); flightInput[k] = true }} onPointerUp={() => (flightInput[k] = false)} onPointerCancel={() => (flightInput[k] = false)} onPointerLeave={() => (flightInput[k] = false)}>{children}</button>
)

function DroneHud() {
  const nav = useApp((s) => s.nav); const f = useApp((s) => s.flight); const [fast, setFast] = useState(false)
  if (nav === 'orbit') return null
  const dirs = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW']
  return (
    <>
      <div className="absolute top-12 left-2 bg-ink/85 border border-ink-line rounded px-3 py-2 text-sm min-w-[170px]">
        <div className="h-cond text-[11px] uppercase tracking-wider text-fg-faint mb-1">{nav === 'drone' ? 'Drone telemetry' : 'First-person'}</div>
        <div className="grid grid-cols-[auto_1fr] gap-x-3 num"><span className="text-fg-muted">Altitude</span><span className="text-right">{fmt(f.alt, 0)} m</span><span className="text-fg-muted">Above ground</span><span className="text-right">{fmt(f.agl, 0)} m</span><span className="text-fg-muted">Speed</span><span className="text-right">{fmt(f.speed, 0)} m/s</span><span className="text-fg-muted">Heading</span><span className="text-right">{fmt(f.heading, 0)}° {dirs[Math.round(f.heading / 45) % 8]}</span></div>
      </div>
      <div className="absolute bottom-3 left-3 flex gap-5 items-end select-none">
        <div className="grid grid-cols-3 gap-1"><span /><Pad k="forward" label="Forward (W)"><ArrowUp size={16} /></Pad><span /><Pad k="left" label="Left (A)"><ArrowLeft size={16} /></Pad><div className="w-9 h-9 flex items-center justify-center text-fg-faint">●</div><Pad k="right" label="Right (D)"><ArrowRight size={16} /></Pad><span /><Pad k="back" label="Backward (S)"><ArrowDown size={16} /></Pad><span /></div>
        {nav === 'drone' && <div className="flex flex-col gap-1"><Pad k="up" label="Up (E)"><ChevronsUp size={16} /></Pad><span className="text-[10px] text-center text-fg-faint">UP / DOWN</span><Pad k="down" label="Down (Q)"><ChevronsDown size={16} /></Pad></div>}
        <div className="grid grid-cols-3 gap-1"><span /><Pad k="pitchU" label="Look up (↑)"><ArrowUp size={14} className="text-steel" /></Pad><span /><Pad k="yawL" label="Turn left (←)"><ArrowLeft size={14} className="text-steel" /></Pad><div className="w-9 h-9 flex items-center justify-center text-[10px] text-fg-faint">LOOK</div><Pad k="yawR" label="Turn right (→)"><ArrowRight size={14} className="text-steel" /></Pad><span /><Pad k="pitchD" label="Look down (↓)"><ArrowDown size={14} className="text-steel" /></Pad><span /></div>
        <button className={cx('h-9 px-3 rounded border text-xs flex items-center gap-1 touch-none', fast ? 'bg-amber/25 border-amber text-amber' : 'bg-ink/85 border-ink-line')} onClick={() => { flightInput.fast = !fast; setFast(!fast) }}><Zap size={13} />Shift · faster</button>
      </div>
      <div className="absolute bottom-3 right-3 text-[11px] text-fg-faint bg-ink/70 rounded px-2 py-1 max-w-[260px] text-right">W/S forward/back · A/D strafe · {nav === 'drone' ? 'Q/E down/up · ' : ''}arrows look · Shift faster</div>
    </>
  )
}

export function Viewer3D({ className }: { className?: string }) {
  const s = useApp(); const scene = s.scene!; const box = useRef<HTMLDivElement>(null)
  const legendKey = LAYER_FOR_MODE[s.viewMode] !== 'rgb' && s.terrain.texture === 'auto' ? LAYER_FOR_MODE[s.viewMode] : s.terrain.texture !== 'auto' && !['rgb', 'grayscale'].includes(s.terrain.texture) ? s.terrain.texture : s.viewMode === 'buildings' ? 'height' : null
  return (
    <div ref={box} className={cx('relative overflow-hidden bg-[#0e1116]', className)}>
      <Canvas shadows dpr={[1, 1.75]} gl={{ preserveDrawingBuffer: true, antialias: true, powerPreference: 'high-performance' }} camera={{ fov: 45, near: 2, far: 40000, position: [300, 1200, 1600] }} onPointerMissed={() => {}}>
        <Content />
      </Canvas>
      <div className="absolute top-2 left-2 flex gap-1.5 pointer-events-none">
        <span className="bg-ink/85 border border-ink-line rounded px-2 py-0.5 text-xs h-cond uppercase tracking-wide">3D terrain · {s.terrain.source.toUpperCase()} mesh · {s.terrain.exag}x <span className="text-amber normal-case">(visualization only)</span></span>
      </div>
      <div className="absolute top-2 right-2 flex gap-1.5">
        <Segmented size="sm" value={s.nav} onChange={(v) => s.set({ nav: v })} options={[{ value: 'orbit', label: 'Orbit' }, { value: 'firstPerson', label: 'First-person' }, { value: 'drone', label: 'Drone' }]} />
        <button title="Reset view" aria-label="Reset view" className="w-7 h-7 flex items-center justify-center bg-ink/85 border border-ink-line rounded hover:bg-ink-raised" onClick={() => s.focus('reset')}><RotateCcw size={14} /></button>
        <button title="Fullscreen" aria-label="Fullscreen" className="w-7 h-7 flex items-center justify-center bg-ink/85 border border-ink-line rounded hover:bg-ink-raised" onClick={() => (document.fullscreenElement ? document.exitFullscreen() : box.current?.requestFullscreen())}><Maximize2 size={13} /></button>
      </div>
      {scene.kind === 'upload-heuristic' && (
        <div role="alert" className="absolute top-10 left-2 right-2 max-w-md bg-amber/15 border border-amber/60 text-amber text-xs rounded px-2.5 py-1.5 pointer-events-none">
          Placeholder surface: this height map came from a brightness heuristic, not a depth model, so it is not a reconstruction of the scene. Use DEPTH_BACKEND=model for real depth estimation.
        </div>
      )}
      {legendKey && <div className={cx('absolute pointer-events-none', s.nav === 'orbit' ? 'bottom-2 left-2' : 'top-2 left-1/2 -translate-x-1/2')}><LegendBar legend={scene.legends[legendKey]} /></div>}
      {s.terrain.source === 'dsm' && <div className="absolute bottom-2 right-2 text-[11px] bg-ink/85 border border-ink-line rounded px-2 py-1 text-fg-muted">DSM mesh: buildings and canopy are baked into the surface</div>}
      <DroneHud />
    </div>
  )
}
