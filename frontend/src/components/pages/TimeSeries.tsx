import { useEffect, useMemo, useRef, useState } from 'react'
import { api, url } from '../../api/client'
import { useApp } from '../../store/useApp'
import { Badge, Card, DemoBadge, Segmented, Spinner, cx } from '../ui'
import { NoScene } from './Dashboard'
import { fmtInt } from '../../lib/geo'

interface V { k: number; tx: number; ty: number }
const CAT_COL: Record<string, string> = { Buildings: '#e0a84a', Roads: '#9cc3de', Terrain: '#d4675c', Vegetation: '#7fbf8f' }

function PanZoom({ view, setView, children, px, className }: { view: V; setView: (v: V) => void; children: React.ReactNode; px: number; className?: string }) {
  const box = useRef<HTMLDivElement>(null); const vr = useRef(view); vr.current = view; const d = useRef<any>(null); const init = useRef(false)
  useEffect(() => { const el = box.current!; if (!init.current && el.clientWidth) { init.current = true; const k = Math.min(el.clientWidth, el.clientHeight) / px; setView({ k, tx: (el.clientWidth - px * k) / 2, ty: (el.clientHeight - px * k) / 2 }) } })
  useEffect(() => {
    const el = box.current!
    const w = (e: WheelEvent) => { e.preventDefault(); const r = el.getBoundingClientRect(), c = vr.current, k = Math.max(0.2, Math.min(12, c.k * Math.exp(-e.deltaY * 0.0015))), mx = e.clientX - r.left, my = e.clientY - r.top; setView({ k, tx: mx - ((mx - c.tx) / c.k) * k, ty: my - ((my - c.ty) / c.k) * k }) }
    el.addEventListener('wheel', w, { passive: false }); return () => el.removeEventListener('wheel', w)
  }, [setView])
  return (
    <div ref={box} className={cx('relative overflow-hidden bg-[#17191c] cursor-grab active:cursor-grabbing', className)} style={{ touchAction: 'none' }}
      onPointerDown={(e) => { if ((e.target as HTMLElement).closest('[data-nodrag]')) return; e.currentTarget.setPointerCapture(e.pointerId); d.current = { x: e.clientX, y: e.clientY, tx: vr.current.tx, ty: vr.current.ty } }}
      onPointerMove={(e) => d.current && setView({ ...vr.current, tx: d.current.tx + e.clientX - d.current.x, ty: d.current.ty + e.clientY - d.current.y })} onPointerUp={() => (d.current = null)}>
      <div style={{ position: 'absolute', width: px, height: px, transform: `translate(${view.tx}px,${view.ty}px) scale(${view.k})`, transformOrigin: '0 0' }}>{children}</div>
    </div>
  )
}

export function TimeSeries() {
  const s = useApp(); const [ts, setTs] = useState<any>(null); const [mode, setMode] = useState<'side' | 'swipe' | 'diff'>('side'); const [a, setA] = useState('2023'); const [b, setB] = useState('2026'); const [pos, setPos] = useState(50)
  const [view, setView] = useState<V>({ k: 1, tx: 0, ty: 0 }); const [cats, setCats] = useState<string[]>([]); const [thr, setThr] = useState(38); const [showPoly, setShowPoly] = useState(true); const [hot, setHot] = useState<string | null>(null)
  const scene = s.scene
  useEffect(() => { if (s.projectId) api.timeseries(s.projectId).then((t) => { setTs(t); if (t.years?.length) { setA(String(t.years[0])); setB(String(t.years[t.years.length - 1])) } }).catch((e) => s.notify(e.message, 'error')) }, [s.projectId]) // eslint-disable-line
  const px = scene?.img_px ?? 1024, mpp = scene?.mpp ?? 2, size = scene?.size_m ?? 2048
  const cv = useRef<HTMLCanvasElement>(null); const [diffPct, setDiffPct] = useState<number | null>(null)
  useEffect(() => {
    if (mode !== 'diff' || !ts?.available) return; let dead = false
    const load = (u: string) => new Promise<HTMLImageElement>((r, j) => { const i = new Image(); i.onload = () => r(i); i.onerror = j; i.src = url(u) })
    Promise.all([load(ts.images[a]), load(ts.images[b])]).then(([ia, ib]) => {
      if (dead || !cv.current) return; const c = cv.current; c.width = px; c.height = px; const g = c.getContext('2d', { willReadFrequently: true })!
      const rd = (im: HTMLImageElement) => { g.clearRect(0, 0, px, px); g.drawImage(im, 0, 0, px, px); return g.getImageData(0, 0, px, px) }
      const A = rd(ia), B = rd(ib), out = g.createImageData(px, px); let n = 0
      for (let i = 0; i < B.data.length; i += 4) {
        const dl = Math.abs(A.data[i] - B.data[i]) + Math.abs(A.data[i + 1] - B.data[i + 1]) + Math.abs(A.data[i + 2] - B.data[i + 2]); const ch = dl > thr
        if (ch) n++
        out.data[i] = ch ? 232 : B.data[i] * 0.42; out.data[i + 1] = ch ? 70 : B.data[i + 1] * 0.42; out.data[i + 2] = ch ? 60 : B.data[i + 2] * 0.42; out.data[i + 3] = 255
      }
      g.putImageData(out, 0, 0); setDiffPct((n / (px * px)) * 100)
    }).catch(() => {})
    return () => { dead = true }
  }, [mode, a, b, thr, ts, px])
  const changes = useMemo(() => (ts?.changes ?? []).filter((c: any) => (!cats.length || cats.includes(c.category)) && inRange(c, a, b)), [ts, cats, a, b])
  if (!scene) return <NoScene />
  if (!ts) return <div className="p-6 text-fg-muted"><Spinner /> Loading…</div>
  if (!ts.available) return <div className="p-6 max-w-xl"><h1 className="h-cond text-2xl font-semibold mb-2">Time series</h1><div className="border border-ink-line rounded p-4 text-fg-muted">{ts.note}</div></div>
  const P = (x: number, y: number) => `${x / mpp},${(size - y) / mpp}`
  const overlay = showPoly && (
    <svg width={px} height={px} style={{ position: 'absolute', left: 0, top: 0, pointerEvents: 'none' }}>
      {changes.map((c: any) => { const col = CAT_COL[c.category], on = hot === c.id; return c.geometry_type === 'polygon'
        ? <polygon key={c.id} points={c.polygon.map(([x, y]: number[]) => P(x, y)).join(' ')} fill={col} fillOpacity={on ? 0.45 : 0.14} stroke={col} strokeWidth={on ? 3 : 1.5} vectorEffect="non-scaling-stroke" />
        : <polyline key={c.id} points={c.line.map(([x, y]: number[]) => P(x, y)).join(' ')} fill="none" stroke={col} strokeWidth={on ? 6 : 3} strokeOpacity={0.8} />
      })}
    </svg>
  )
  const img = (y: string) => <img src={url(ts.images[y])} width={px} height={px} draggable={false} alt={`Imagery ${y}`} style={{ position: 'absolute', left: 0, top: 0 }} />
  return (
    <div className="h-full flex flex-col min-h-0">
      <div className="px-5 py-3 border-b border-ink-line flex flex-wrap items-center gap-3">
        <h1 className="h-cond text-2xl font-semibold">Time series</h1><DemoBadge label="Demonstration data" />
        <Segmented value={mode} onChange={setMode} options={[{ value: 'side', label: 'Side-by-side' }, { value: 'swipe', label: 'Swipe' }, { value: 'diff', label: 'Difference' }]} />
        <div className="flex items-center gap-1.5 text-sm">From <select value={a} onChange={(e) => setA(e.target.value)}>{ts.years.map((y: number) => <option key={y}>{y}</option>)}</select> to <select value={b} onChange={(e) => setB(e.target.value)}>{ts.years.map((y: number) => <option key={y}>{y}</option>)}</select></div>
        <label className="flex items-center gap-1.5 text-sm ml-2"><input type="checkbox" checked={showPoly} onChange={(e) => setShowPoly(e.target.checked)} />Change outlines</label>
        {mode === 'diff' && <label className="flex items-center gap-2 text-sm">Sensitivity<input type="range" min={12} max={120} value={150 - thr} onChange={(e) => setThr(150 - Number(e.target.value))} /></label>}
      </div>
      <div className="flex-1 min-h-0 flex">
        <div className="flex-1 min-w-0 flex">
          {mode === 'side' && [a, b].map((y, i) => (
            <div key={i} className={cx('relative flex-1 min-w-0', i === 0 && 'border-r border-ink-line')}><PanZoom view={view} setView={setView} px={px} className="w-full h-full">{img(y)}{overlay}</PanZoom>
              <span className="absolute top-2 left-2 bg-ink/85 border border-ink-line rounded px-2 py-0.5 h-cond text-sm">{y}</span></div>))}
          {mode === 'swipe' && (
            <div className="relative flex-1"><PanZoom view={view} setView={setView} px={px} className="w-full h-full">
              {img(a)}<div style={{ position: 'absolute', inset: 0, clipPath: `inset(0 0 0 ${pos}%)` }}>{img(b)}</div>{overlay}
              <div data-nodrag style={{ position: 'absolute', top: 0, bottom: 0, left: `${pos}%`, width: 0 }}>
                <div className="absolute top-0 bottom-0 bg-white/90" style={{ width: 2 / view.k, left: -1 / view.k }} />
                <div role="slider" aria-label="Comparison divider" aria-valuenow={Math.round(pos)} tabIndex={0} className="absolute bg-white rounded-full border-2 border-ink flex items-center justify-center text-ink font-bold cursor-ew-resize"
                  style={{ width: 30 / view.k, height: 30 / view.k, left: -15 / view.k, top: '50%', marginTop: -15 / view.k, fontSize: 12 / view.k }}
                  onKeyDown={(e) => { if (e.key === 'ArrowLeft') setPos((p) => Math.max(0, p - 2)); if (e.key === 'ArrowRight') setPos((p) => Math.min(100, p + 2)) }}
                  onPointerDown={(e) => { e.stopPropagation(); const host = e.currentTarget.parentElement!.parentElement!.getBoundingClientRect(); (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId); (e.currentTarget as any)._h = host }}
                  onPointerMove={(e) => { const h = (e.currentTarget as any)._h; if (h && e.buttons) setPos(Math.max(0, Math.min(100, ((e.clientX - h.left - view.tx) / view.k / px) * 100))) }}>⇆</div>
              </div></PanZoom>
              <span className="absolute top-2 left-2 bg-ink/85 border border-ink-line rounded px-2 py-0.5 h-cond text-sm">{a}</span><span className="absolute top-2 right-2 bg-ink/85 border border-ink-line rounded px-2 py-0.5 h-cond text-sm">{b}</span></div>)}
          {mode === 'diff' && (
            <div className="relative flex-1"><PanZoom view={view} setView={setView} px={px} className="w-full h-full"><canvas ref={cv} width={px} height={px} style={{ position: 'absolute', left: 0, top: 0, width: px, height: px }} />{overlay}</PanZoom>
              <span className="absolute top-2 left-2 bg-ink/85 border border-ink-line rounded px-2 py-0.5 text-sm">Changed pixels between {a} and {b} in red{diffPct !== null && ` · ${diffPct.toFixed(2)}% of the scene`}</span></div>)}
        </div>
        <aside className="w-80 shrink-0 border-l border-ink-line bg-ink-panel overflow-auto p-3.5 space-y-3">
          <div className="flex flex-wrap gap-1.5">{Object.keys(CAT_COL).map((c) => <button key={c} onClick={() => setCats((x) => (x.includes(c) ? x.filter((q) => q !== c) : [...x, c]))} className={cx('px-2 py-1 rounded border text-xs flex items-center gap-1.5', cats.includes(c) ? 'border-steel bg-steel/15' : 'border-ink-line text-fg-muted')}><span className="w-2.5 h-2.5 rounded-sm" style={{ background: CAT_COL[c] }} />{c} {ts.summary.by_category[c]?.count ?? 0}</button>)}</div>
          <div className="text-xs text-fg-faint">{ts.note}</div>
          <div className="space-y-1.5">{changes.map((c: any) => (
            <div key={c.id} onMouseEnter={() => setHot(c.id)} onMouseLeave={() => setHot(null)} className={cx('border rounded p-2 text-sm', hot === c.id ? 'border-steel' : 'border-ink-line')}>
              <div className="flex items-center justify-between gap-2"><span className="font-medium">{c.change_type}</span><Badge>{c.period}</Badge></div>
              <div className="text-xs text-fg-muted mt-0.5">{c.description}</div><div className="text-xs num mt-0.5 flex justify-between"><span style={{ color: CAT_COL[c.category] }}>{c.category}</span><span>{fmtInt(c.area_m2)} m² · {Math.round(c.confidence * 100)}%</span></div>
            </div>))}{changes.length === 0 && <div className="text-sm text-fg-faint">No changes recorded for this selection.</div>}</div>
        </aside>
      </div>
    </div>
  )
}
function inRange(c: any, a: string, b: string) { const lo = Math.min(Number(a), Number(b)), hi = Math.max(Number(a), Number(b)); return c.year > lo && c.year <= hi }
