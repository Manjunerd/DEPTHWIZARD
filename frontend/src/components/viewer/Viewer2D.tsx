import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Maximize2, Minus, Plus, ScanSearch } from 'lucide-react'
import { url } from '../../api/client'
import { LAYER_FOR_MODE, MODE_LABEL, useApp } from '../../store/useApp'
import { captureRegistry } from '../../lib/flight'
import { colorAt, fmt, fmtArea, fmtLen, sampleGrid } from '../../lib/geo'
import { LegendBar, cx } from '../ui'

const ROAD_STYLE: Record<string, { w: number; c: string; dash?: string }> = {
  highway: { w: 2.4, c: '#f1e7b6' }, primary: { w: 2, c: '#f1e7b6' }, secondary: { w: 1.6, c: '#e9dfae' }, street: { w: 1, c: '#e0d8b8' }, track: { w: 1, c: '#d8b98a', dash: '4 3' },
}
interface View { k: number; tx: number; ty: number }

export function Viewer2D({ className }: { className?: string }) {
  const s = useApp()
  const { scene, buildings, vectors, contours, gcps, measurements, selection, draft, tool, hover, overlays, viewMode, viewImage } = s
  const box = useRef<HTMLDivElement>(null)
  const svgRef = useRef<SVGSVGElement>(null)
  const [v, setV] = useState<View>({ k: 1, tx: 0, ty: 0 })
  const vr = useRef(v); vr.current = v
  const [cursor, setCursor] = useState<string>('crosshair')
  const drag = useRef<{ x: number; y: number; tx: number; ty: number; moved: boolean } | null>(null)
  const fitted = useRef<string | null>(null)

  const mpp = scene?.mpp ?? 2, size = scene?.size_m ?? 2048, px = scene?.img_px ?? 1024
  const toPx = useCallback((x: number, y: number): [number, number] => [x / mpp, (size - y) / mpp], [mpp, size])

  const fitBox = useCallback((bb?: [number, number, number, number]) => {
    const el = box.current; if (!el || !scene) return
    const [bx0, by0, bx1, by1] = bb ?? [0, 0, px, px]
    const w = el.clientWidth, h = el.clientHeight, bw = bx1 - bx0, bh = by1 - by0
    const k = Math.min(w / bw, h / bh) * (bb ? 0.9 : 0.96)
    setV({ k, tx: (w - bw * k) / 2 - bx0 * k, ty: (h - bh * k) / 2 - by0 * k })
  }, [scene, px])
  const bboxToPx = useCallback((x0: number, y0: number, x1: number, y1: number): [number, number, number, number] => { const [a, b] = toPx(x0, y1), [c, d] = toPx(x1, y0); return [a, b, c, d] }, [toPx])

  useLayoutEffect(() => { if (scene && fitted.current !== scene.id + ':' + scene.img_px) { fitted.current = scene.id + ':' + scene.img_px; fitBox() } }, [scene, fitBox])
  useEffect(() => { const el = box.current; if (!el) return; const ro = new ResizeObserver(() => { if (fitted.current) fitBox() }); ro.observe(el); return () => ro.disconnect() }, [fitBox]) // keeps the scene framed on resize

  // camera-style focus requests shared with the 3D view
  useEffect(() => {
    const f = s.focusReq; if (!f || !scene) return
    if (f.kind === 'scene' || f.kind === 'reset') return fitBox()
    if (f.kind === 'region' && f.bbox) return fitBox(bboxToPx(...f.bbox))
    let cx0 = f.x, cy0 = f.y, r = 150
    if (f.kind === 'building') { const b = buildings.find((q) => q.id === f.id) ?? buildings.find((q) => q.id === selection.buildingId); if (b) { cx0 = b.centroid[0]; cy0 = b.centroid[1]; r = 70 } }
    if (f.kind === 'selection' && selection.point) { cx0 = selection.point.x; cy0 = selection.point.y; const b = buildings.find((q) => q.id === selection.buildingId); r = b ? 70 : 180 }
    if (cx0 !== undefined && cy0 !== undefined) fitBox(bboxToPx(cx0 - r, cy0 - r, cx0 + r, cy0 + r))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [s.focusReq])

  const toScene = (cxp: number, cyp: number): [number, number] => {
    const r = box.current!.getBoundingClientRect(); const cur = vr.current
    const ppx = (cxp - r.left - cur.tx) / cur.k, ppy = (cyp - r.top - cur.ty) / cur.k
    return [ppx * mpp, size - ppy * mpp]
  }

  useEffect(() => {
    const el = box.current; if (!el) return
    const wheel = (e: WheelEvent) => {
      e.preventDefault(); const r = el.getBoundingClientRect(); const cur = vr.current
      const f = Math.exp(-e.deltaY * 0.0015), k = Math.max(0.15, Math.min(24, cur.k * f)), mx = e.clientX - r.left, my = e.clientY - r.top
      setV({ k, tx: mx - ((mx - cur.tx) / cur.k) * k, ty: my - ((my - cur.ty) / cur.k) * k })
    }
    el.addEventListener('wheel', wheel, { passive: false }); return () => el.removeEventListener('wheel', wheel)
  }, [])

  const onDown = (e: React.PointerEvent) => { (e.target as Element).setPointerCapture?.(e.pointerId); drag.current = { x: e.clientX, y: e.clientY, tx: vr.current.tx, ty: vr.current.ty, moved: false }; setCursor('grabbing') }
  const onMove = (e: React.PointerEvent) => {
    const d = drag.current
    if (d) { const dx = e.clientX - d.x, dy = e.clientY - d.y; if (Math.hypot(dx, dy) > 3) d.moved = true; if (d.moved) setV({ ...vr.current, tx: d.tx + dx, ty: d.ty + dy }); return }
    if (scene) { const [x, y] = toScene(e.clientX, e.clientY); if (x >= 0 && y >= 0 && x <= size && y <= size) s.set({ hover: { x, y, source: '2d' } }) }
  }
  const onUp = (e: React.PointerEvent) => {
    const d = drag.current; drag.current = null; setCursor(tool === 'select' ? 'crosshair' : 'cell')
    if (d && !d.moved && scene) { const [x, y] = toScene(e.clientX, e.clientY); if (x >= 0 && y >= 0 && x <= size && y <= size) s.mapClick(x, y) }
  }
  const onLeave = () => { if (useApp.getState().hover?.source === '2d') s.set({ hover: null }) }
  useEffect(() => setCursor(tool === 'select' ? 'crosshair' : 'cell'), [tool])

  const zoomBy = (f: number) => { const el = box.current!; const cur = vr.current; const k = Math.max(0.15, Math.min(24, cur.k * f)); const mx = el.clientWidth / 2, my = el.clientHeight / 2; setV({ k, tx: mx - ((mx - cur.tx) / cur.k) * k, ty: my - ((my - cur.ty) / cur.k) * k }) }

  // --- layers
  const baseUrl = useMemo(() => {
    if (!scene) return ''
    if (viewImage) { const a = scene.additional_views.find((q) => q.id === viewImage); if (a) return url(a.url) }
    const l = LAYER_FOR_MODE[viewMode]; return url(l === 'rgb' ? scene.urls.rgb : scene.urls[l])
  }, [scene, viewMode, viewImage])
  const overlayUrl = s.overlayLayer !== 'none' && scene ? url(scene.urls[s.overlayLayer]) : ''
  const legendKey = viewImage ? null : LAYER_FOR_MODE[viewMode] === 'rgb' ? (viewMode === 'buildings' ? 'height' : null) : LAYER_FOR_MODE[viewMode]

  const contourPaths = useMemo(() => contours?.levels.map((lv) => ({ el: lv.elevation, index: lv.index, d: lv.lines.map((ln) => 'M' + ln.map(([x, y]) => `${(x / mpp).toFixed(1)} ${((size - y) / mpp).toFixed(1)}`).join('L')).join('') })) ?? [], [contours, mpp, size])
  const roadFeats = useMemo(() => vectors?.roads?.features ?? [], [vectors])
  const showContours = overlays.contours || viewMode === 'contours'
  const heightLegend = scene?.legends.height

  // screenshot of the current 2D view (base image + vector overlay)
  useEffect(() => {
    captureRegistry['2d'] = async () => {
      const el = box.current!, w = el.clientWidth, h = el.clientHeight, cur = vr.current
      const cv = document.createElement('canvas'); cv.width = w * 2; cv.height = h * 2; const ctx = cv.getContext('2d')!; ctx.scale(2, 2); ctx.fillStyle = '#1a1c1f'; ctx.fillRect(0, 0, w, h)
      const load = (src: string) => new Promise<HTMLImageElement>((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = rej; im.src = src })
      ctx.imageSmoothingQuality = 'high'; ctx.drawImage(await load(baseUrl), cur.tx, cur.ty, px * cur.k, px * cur.k)
      if (overlayUrl) { ctx.globalAlpha = s.overlayOpacity; ctx.drawImage(await load(overlayUrl), cur.tx, cur.ty, px * cur.k, px * cur.k); ctx.globalAlpha = 1 }
      const svg = svgRef.current!; const inner = new XMLSerializer().serializeToString(svg).replace(/^<svg[^>]*>/, '').replace(/<\/svg>$/, '')
      const composite = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><g transform="translate(${cur.tx} ${cur.ty}) scale(${cur.k})">${inner}</g></svg>`
      const im = await load('data:image/svg+xml;charset=utf-8,' + encodeURIComponent(composite)); ctx.drawImage(im, 0, 0, w, h)
      return cv.toDataURL('image/png')
    }
    return () => { delete captureRegistry['2d'] }
  })

  if (!scene) return null
  const inv = 1 / v.k
  const P = (x: number, y: number) => toPx(x, y)
  const hoverInfo = hover ? { el: s.dem ? sampleGrid(s.dem, hover.x, hover.y) : 0 } : null
  const selPx = selection.point ? P(selection.point.x, selection.point.y) : null
  const selB = selection.buildingId ? buildings.find((b) => b.id === selection.buildingId) : null
  const label = (t: string, x: number, y: number, color = '#e0a84a', dy = -10) => (
    <g transform={`translate(${x} ${y}) scale(${inv})`}><text y={dy} textAnchor="middle" fontSize="11" fontWeight="600" fill={color} stroke="#14161a" strokeWidth="3.2" paintOrder="stroke" style={{ fontFamily: 'Barlow, sans-serif' }}>{t}</text></g>
  )

  return (
    <div className={cx('relative overflow-hidden bg-[#17191c] select-none', className)} ref={box} style={{ cursor, touchAction: 'none' }} onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerLeave={onLeave}
      onDoubleClick={() => tool === 'area' && s.finishArea()}>
      <div style={{ position: 'absolute', left: 0, top: 0, width: px, height: px, transform: `translate(${v.tx}px, ${v.ty}px) scale(${v.k})`, transformOrigin: '0 0', willChange: 'transform' }}>
        <img src={baseUrl} width={px} height={px} draggable={false} alt="" style={{ position: 'absolute', opacity: s.baseOpacity, imageRendering: v.k > 3 ? 'pixelated' : 'auto', filter: viewMode === 'buildings' ? 'brightness(0.7) saturate(0.8)' : undefined }} />
        {overlayUrl && <img src={overlayUrl} width={px} height={px} draggable={false} alt="" style={{ position: 'absolute', opacity: s.overlayOpacity, mixBlendMode: 'normal' }} />}
        <svg ref={svgRef} width={px} height={px} viewBox={`0 0 ${px} ${px}`} style={{ position: 'absolute', overflow: 'visible', pointerEvents: 'none' }}>
          {overlays.roads && roadFeats.map((f: any) => { const st = ROAD_STYLE[f.properties.class] ?? ROAD_STYLE.street; return <polyline key={f.properties.id} vectorEffect="non-scaling-stroke" fill="none" stroke={st.c} strokeWidth={st.w} strokeDasharray={st.dash} strokeOpacity={0.55} points={f.properties.points_xy.map(([x, y]: number[]) => P(x, y).join(',')).join(' ')} /> })}
          {showContours && contourPaths.map((c) => <path key={c.el} d={c.d} fill="none" vectorEffect="non-scaling-stroke" stroke={c.index ? '#f0c878' : '#ffffff'} strokeOpacity={c.index ? 0.95 : 0.55} strokeWidth={c.index ? 1.3 : 0.7} />)}
          {showContours && overlays.labels && contours?.labels.map((l, i) => { const [x, y] = P(l.x, l.y); return <g key={i}>{label(`${l.elevation.toFixed(0)}`, x, y, '#f0c878', 4)}</g> })}
          {overlays.buildings && buildings.map((b) => {
            const col = viewMode === 'buildings' && heightLegend ? colorAt(heightLegend.stops, b.height / 36) : '#e0a84a'
            return <polygon key={b.id} points={b.footprint.map(([x, y]) => P(x, y).join(',')).join(' ')} vectorEffect="non-scaling-stroke" fill={viewMode === 'buildings' ? col : 'none'} fillOpacity={0.85} stroke={viewMode === 'buildings' ? '#111' : col} strokeWidth={viewMode === 'buildings' ? 0.8 : 1.1} strokeOpacity={0.9} />
          })}
          {overlays.labels && overlays.buildings && buildings.map((b) => { const [x, y] = P(b.centroid[0], b.centroid[1]); return <g key={'l' + b.id}>{label(b.id.replace('B-', ''), x, y, '#f3f0e6', -8)}</g> })}
          {selB && <polygon points={selB.footprint.map(([x, y]) => P(x, y).join(',')).join(' ')} vectorEffect="non-scaling-stroke" fill="#e0a84a" fillOpacity={0.4} stroke="#e0a84a" strokeWidth={2} />}
          {overlays.measurements && measurements.map((m) => {
            const pts = m.points_xy.map(([x, y]) => P(x, y)); const path = pts.map((p) => p.join(',')).join(' ')
            const mid = pts[Math.floor(pts.length / 2)] ?? pts[0]
            const r = m.result; const txt = m.type === 'distance' ? fmtLen(r.distance_m) : m.type === 'area' ? fmtArea(r.area_m2) : m.type === 'height' ? `${fmt(r.height_m)} m` : `${fmt(r.elevation)} m`
            return (
              <g key={m.id}>
                {m.type === 'area' && <polygon points={path} vectorEffect="non-scaling-stroke" fill="#e0a84a" fillOpacity={0.14} stroke="#e0a84a" strokeWidth={1.6} />}
                {(m.type === 'distance' || m.type === 'height') && <polyline points={path} vectorEffect="non-scaling-stroke" fill="none" stroke={m.type === 'height' ? '#9cc3de' : '#e0a84a'} strokeWidth={1.8} strokeDasharray={m.type === 'height' ? '5 3' : undefined} />}
                {pts.map((p, i) => <circle key={i} cx={p[0]} cy={p[1]} r={2.6 * inv} fill="#14161a" stroke={m.type === 'height' ? '#9cc3de' : '#e0a84a'} strokeWidth={1.4 * inv} />)}
                {label(txt, mid[0], mid[1], m.type === 'height' ? '#9cc3de' : '#e0a84a')}
              </g>
            )
          })}
          {draft.length > 0 && (
            <g>
              {draft.length > 1 && <polyline points={draft.map(([x, y]) => P(x, y).join(',')).join(' ')} vectorEffect="non-scaling-stroke" fill={tool === 'area' ? '#e0a84a' : 'none'} fillOpacity={0.12} stroke="#f5d08a" strokeWidth={1.6} strokeDasharray="4 3" />}
              {hover && hover.source === '2d' && <line vectorEffect="non-scaling-stroke" x1={P(draft[draft.length - 1][0], draft[draft.length - 1][1])[0]} y1={P(draft[draft.length - 1][0], draft[draft.length - 1][1])[1]} x2={P(hover.x, hover.y)[0]} y2={P(hover.x, hover.y)[1]} stroke="#f5d08a" strokeWidth={1.2} strokeDasharray="2 3" />}
              {draft.map(([x, y], i) => { const p = P(x, y); return <circle key={i} cx={p[0]} cy={p[1]} r={3 * inv} fill="#f5d08a" stroke="#14161a" strokeWidth={inv} /> })}
            </g>
          )}
          {overlays.gcps && gcps.map((g) => { const [x, y] = P(g.x, g.y); const off = g.enabled === false; return (
            <g key={g.id} transform={`translate(${x} ${y}) scale(${inv})`} opacity={off ? 0.4 : 1}>
              <rect x="-6" y="-6" width="12" height="12" fill="none" stroke="#7fd0a0" strokeWidth="1.6" transform="rotate(45)" /><circle r="1.6" fill="#7fd0a0" />
              <text y="-11" textAnchor="middle" fontSize="10.5" fontWeight="600" fill="#7fd0a0" stroke="#14161a" strokeWidth="3" paintOrder="stroke">{g.label}</text>
            </g>) })}
          {hover && hover.source === '3d' && (() => { const [x, y] = P(hover.x, hover.y); return <circle cx={x} cy={y} r={7 * inv} fill="none" stroke="#9cc3de" strokeWidth={1.6 * inv} /> })()}
          {selPx && (
            <g transform={`translate(${selPx[0]} ${selPx[1]}) scale(${inv})`}>
              <circle r="9" fill="none" stroke="#e0a84a" strokeWidth="2" /><circle r="2.2" fill="#e0a84a" />
              <path d="M-15 0H-11M11 0H15M0 -15V-11M0 11V15" stroke="#e0a84a" strokeWidth="1.6" />
            </g>
          )}
        </svg>
      </div>

      <div className="absolute top-2 left-2 flex gap-1.5 items-center pointer-events-none">
        <span className="bg-ink/85 border border-ink-line rounded px-2 py-0.5 text-xs h-cond uppercase tracking-wide">2D · {viewImage ? scene.additional_views.find((a) => a.id === viewImage)?.direction + ' view' : MODE_LABEL[viewMode]}</span>
        {tool !== 'select' && <span className="bg-amber/20 border border-amber/50 text-amber rounded px-2 py-0.5 text-xs h-cond uppercase tracking-wide">{tool === 'area' ? 'Area: click points, double-click to finish' : tool === 'height' ? (draft.length ? 'Height: click object top' : 'Height: click ground point') : tool === 'distance' ? (draft.length ? 'Distance: click end point' : 'Distance: click start point') : tool === 'gcp' ? 'GCP: click a location' : 'Point'}</span>}
      </div>
      <div className="absolute top-2 right-2 flex flex-col gap-1">
        {[{ i: <Plus size={15} />, f: () => zoomBy(1.4), t: 'Zoom in' }, { i: <Minus size={15} />, f: () => zoomBy(1 / 1.4), t: 'Zoom out' }, { i: <ScanSearch size={15} />, f: () => fitBox(), t: 'Fit to scene' }, { i: <Maximize2 size={14} />, f: () => (document.fullscreenElement ? document.exitFullscreen() : box.current?.requestFullscreen()), t: 'Fullscreen' }].map((b, i) => (
          <button key={i} title={b.t} aria-label={b.t} onPointerDown={(e) => e.stopPropagation()} onPointerUp={(e) => e.stopPropagation()} onClick={b.f} className="w-7 h-7 flex items-center justify-center bg-ink/85 border border-ink-line rounded hover:bg-ink-raised">{b.i}</button>
        ))}
      </div>
      <div className="absolute bottom-2 left-2 flex flex-col gap-1.5 pointer-events-none">
        {legendKey && <LegendBar legend={scene.legends[legendKey]} />}
        {s.overlayLayer !== 'none' && <LegendBar legend={scene.legends[s.overlayLayer]} />}
      </div>
      {hover && hover.source === '2d' && hoverInfo && <div className="absolute bottom-2 right-2 bg-ink/85 border border-ink-line rounded px-2 py-0.5 text-xs num pointer-events-none">{fmt(hoverInfo.el)} m</div>}
      <div className="absolute bottom-2 left-1/2 -translate-x-1/2 text-[11px] text-fg-faint pointer-events-none bg-ink/60 rounded px-1.5">{Math.round((v.k * mpp) * 100) / 100 >= 1 ? '' : ''}scale 1 px = {mpp.toFixed(1)} m / zoom {v.k.toFixed(2)}x</div>
    </div>
  )
}
