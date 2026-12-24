import { useEffect, useMemo, useState } from 'react'
import { ArrowRight, Database, FilePlus2, Layers, PlayCircle, Send, Sparkles } from 'lucide-react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api, url } from '../../api/client'
import { useApp } from '../../store/useApp'
import { Badge, Btn, Card, DemoBadge, Spinner, Stat, Row } from '../ui'
import { AX, COL, GRID, TIP } from '../ui/charts'
import { fmt, fmtInt, fmtLat, fmtLon } from '../../lib/geo'

const STAGE_LABELS = ['Upload', 'Image validation', 'Metadata extraction & preprocessing', 'Depth estimation', 'Depth refinement', 'Confidence estimation', 'Scale calibration', 'DSM generation', 'Terrain construction', 'Texture projection', 'Building detection & analysis', '3D visualization']

export function ContourBackdrop({ className = '' }: { className?: string }) {
  const { contours, scene } = useApp()
  const paths = useMemo(() => {
    if (!contours || !scene) return null
    return contours.levels.map((lv) => ({ e: lv.elevation, idx: lv.index, d: lv.lines.map((l) => 'M' + l.map(([x, y]) => `${x.toFixed(0)} ${(scene.size_m - y).toFixed(0)}`).join('L')).join('') }))
  }, [contours, scene])
  return (
    <svg className={className} viewBox={paths ? `0 0 ${scene!.size_m} ${scene!.size_m}` : '0 0 400 200'} preserveAspectRatio="xMidYMid slice" aria-hidden>
      {paths ? paths.map((p) => <path key={p.e} d={p.d} fill="none" stroke="#7aa7c7" strokeOpacity={p.idx ? 0.5 : 0.22} strokeWidth={p.idx ? 2.4 : 1.2} vectorEffect="non-scaling-stroke" />)
        : [0, 1, 2, 3, 4, 5, 6].map((i) => <path key={i} d={`M-10 ${150 - i * 14} C 90 ${110 - i * 16}, 160 ${190 - i * 12}, 250 ${120 - i * 14} S 380 ${60 - i * 8}, 420 ${90 - i * 12}`} fill="none" stroke="#7aa7c7" strokeOpacity={0.25} vectorEffect="non-scaling-stroke" />)}
    </svg>
  )
}

export function Logo({ size = 28 }: { size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden><rect width="32" height="32" rx="6" fill="#2f343a" /><g fill="none" stroke="#7aa7c7" strokeWidth="1.7"><path d="M4 22c4-2 6-8 12-8s8 5 12 3" /><path d="M4 17c4-2 7-8 12-8s7 4 12 3" opacity=".7" /><path d="M4 12c4-1 8-6 12-6s7 3 12 2" opacity=".45" /></g><circle cx="16" cy="14" r="2" fill="#e0a84a" /></svg>
}

export function NoScene() {
  const s = useApp()
  return (
    <div className="h-full overflow-auto relative">
      <ContourBackdrop className="absolute inset-0 w-full h-full opacity-60 pointer-events-none" />
      <div className="relative max-w-3xl mx-auto px-6 py-20 text-center">
        <Logo size={56} />
        <h1 className="h-cond text-5xl font-bold tracking-wide mt-4">DEPTHWIZARD</h1>
        <p className="text-lg text-fg-muted mt-1">Single Image → Elevation → 3D Intelligence</p>
        <p className="text-sm text-fg-faint mt-5 max-w-xl mx-auto">Convert a 2D optical satellite image into an estimated elevation surface, then explore, measure and analyse the result in linked 2D and 3D views. This prototype runs end-to-end on a synthetic demo scene.</p>
        <div className="mt-8 flex flex-col items-center gap-3">
          <Btn variant="primary" size="lg" onClick={() => s.loadDemo()} disabled={s.backend === 'down' || !!s.loading} className="text-lg px-10 py-4 h-cond uppercase tracking-wider">{s.loading ? <Spinner size={20} /> : <PlayCircle size={22} />}Load Demo Scene</Btn>
          <div className="flex gap-2"><Btn onClick={() => s.set({ newAnalysisOpen: true })}><FilePlus2 size={15} />New Analysis</Btn><Btn onClick={() => s.go('datasets')}><Database size={15} />Import Dataset</Btn></div>
          {s.backend === 'down' && <div className="text-sm text-bad max-w-md mt-3">The backend is not reachable. Start it with <code className="bg-ink-raised px-1 rounded">uvicorn app.main:app --port 8000</code> from the backend folder, then reload.</div>}
        </div>
        {s.projects.filter((p) => p.status === 'ready' && p.id !== 'demo').length > 0 && (
          <Card title="Recent analysis" className="mt-10 text-left"><RecentList /></Card>
        )}
      </div>
    </div>
  )
}

function RecentList() {
  const s = useApp()
  const list = s.projects.filter((p) => p.status === 'ready' || p.id === 'demo').slice(0, 6)
  return (
    <div className="divide-y divide-ink-soft">
      {list.map((p) => (
        <div key={p.id} className="flex items-center gap-3 py-2 text-sm">
          <div className="flex-1 min-w-0"><div className="truncate font-medium">{p.name}</div><div className="text-xs text-fg-faint">{p.source} · {p.mode ?? 'n/a'} · {new Date(p.created * 1000).toLocaleString()}</div></div>
          {p.id === 'demo' && <DemoBadge label="demo" />}
          <Btn size="sm" onClick={async () => { await s.loadProject(p.id); s.go('workspace') }}>Open <ArrowRight size={12} /></Btn>
        </div>
      ))}
    </div>
  )
}

function QuickAsk() {
  const s = useApp(); const [q, setQ] = useState(''); const last = [...s.chat].reverse().find((m) => m.role === 'assistant')
  const ask = (t: string) => { if (t.trim()) { s.sendChat(t); setQ('') } }
  return (
    <div>
      <div className="flex flex-wrap gap-1.5 mb-2">{['What is the highest point?', 'Which building is tallest?', 'Which areas are steep?'].map((t) => <button key={t} className="text-xs px-2 py-1 rounded-full border border-ink-line text-fg-muted hover:bg-ink-raised" onClick={() => ask(t)}>{t}</button>)}</div>
      <form className="flex gap-1.5" onSubmit={(e) => { e.preventDefault(); ask(q) }}><input type="text" className="flex-1" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask about the scene…" /><Btn type="submit" size="sm" variant="primary" aria-label="Send"><Send size={13} /></Btn></form>
      {last && <div className="mt-2 text-sm border-l-2 border-steel pl-2.5 text-fg leading-relaxed">{last.text}</div>}
      <button className="text-xs text-steel hover:underline mt-2" onClick={() => s.go('assistant')}>Open the full assistant</button>
    </div>
  )
}

export function Dashboard() {
  const s = useApp(); const { scene, project } = s
  const [news, setNews] = useState<any>(null)
  useEffect(() => { if (s.projectId) api.news(s.projectId).then(setNews).catch(() => {}) }, [s.projectId])
  if (!scene) return <NoScene />
  const st = scene.stats; const pipe = project?.pipeline
  const stages = pipe?.stages ?? STAGE_LABELS.map((l) => ({ id: l, label: l, state: 'done', detail: '' }))
  const bh = s.buildings.map((b) => ({ id: b.id.replace('B-', ''), h: b.height }))
  return (
    <div className="h-full overflow-auto">
      <div className="relative border-b border-ink-line overflow-hidden">
        <ContourBackdrop className="absolute inset-0 w-full h-full opacity-50 pointer-events-none" />
        <div className="relative px-6 py-6 flex flex-wrap items-end gap-4 justify-between bg-gradient-to-r from-ink/90 to-ink/40">
          <div><h1 className="h-cond text-4xl font-bold tracking-wide">DEPTHWIZARD</h1><p className="text-fg-muted">Single Image → Elevation → 3D Intelligence</p></div>
          <div className="flex gap-2 flex-wrap"><Btn onClick={() => s.set({ newAnalysisOpen: true })}><FilePlus2 size={15} />New Analysis</Btn><Btn onClick={() => s.go('datasets')}><Database size={15} />Import Dataset</Btn><Btn variant="primary" onClick={() => s.loadDemo()}><PlayCircle size={15} />Load Demo Scene</Btn></div>
        </div>
      </div>
      <div className="p-5 grid grid-cols-12 gap-4">
        <Card className="col-span-12 lg:col-span-5" title="Current scene" right={scene.is_synthetic ? <DemoBadge /> : <Badge>{scene.kind}</Badge>}>
          <div className="flex gap-3">
            <img src={url(scene.urls.rgb)} alt="Scene thumbnail" className="w-36 h-36 object-cover rounded border border-ink-line" />
            <div className="min-w-0 flex-1"><div className="h-cond text-xl font-semibold truncate">{scene.name}</div><div className="text-xs text-fg-muted">{scene.district}</div>
              <div className="mt-2 text-xs space-y-0.5 text-fg-muted num"><div>{fmtLat(scene.bounds.north)} → {fmtLat(scene.bounds.south)}</div><div>{fmtLon(scene.bounds.west)} → {fmtLon(scene.bounds.east)}</div><div>{fmtInt(scene.size_m)} m extent · {scene.img_px} px · {fmt(scene.mpp)} m/px</div><div>{scene.crs}</div><div>Mode: {scene.processing?.mode}</div></div></div>
          </div>
          <div className="flex gap-2 mt-3"><Btn size="sm" variant="primary" onClick={() => s.go('workspace')}>Open workspace <ArrowRight size={12} /></Btn><Btn size="sm" onClick={() => s.go('viewer3d')}>3D view</Btn></div>
        </Card>
        <Card className="col-span-12 lg:col-span-4" title="Processing status" right={s.projectId === 'demo' ? <Btn size="sm" variant="ghost" onClick={() => s.startProcessing('demo', 'demo_replay')}>Replay</Btn> : null}>
          <ul className="space-y-1">{stages.map((g) => <li key={g.id} className="flex items-center gap-2 text-sm"><span className={g.state === 'done' ? 'text-ok' : g.state === 'error' ? 'text-bad' : 'text-fg-faint'}>{g.state === 'done' ? '✓' : g.state === 'error' ? '✕' : '·'}</span><span className={g.state === 'pending' ? 'text-fg-faint' : ''}>{g.label}</span></li>)}</ul>
          <div className="text-[11px] text-fg-faint mt-2">{pipe ? `Last run: ${pipe.mode}` : 'Pre-computed synthetic products'}</div>
        </Card>
        <Card className="col-span-12 lg:col-span-3" title="Confidence"><Stat label="Mean confidence" value={fmt(st.confidence.mean * 100, 0)} unit="%" sub={`min ${fmt(st.confidence.min * 100, 0)}%`} />
          <div className="h-24 mt-2"><ResponsiveContainer><BarChart data={st.confidence.histogram.map((h) => ({ x: h.lo.toFixed(2), c: h.count }))}><Bar dataKey="c" fill={COL.steel} radius={[2, 2, 0, 0]} /><XAxis dataKey="x" {...AX} interval={3} /><Tooltip {...TIP} /></BarChart></ResponsiveContainer></div></Card>
        <Card className="col-span-12 md:col-span-6 lg:col-span-4" title="Elevation statistics">
          <div className="grid grid-cols-3 gap-3"><Stat label="Min" value={fmt(st.dem.min)} unit="m" /><Stat label="Mean" value={fmt(st.dem.mean)} unit="m" /><Stat label="Max" value={fmt(st.dem.max)} unit="m" /></div>
          <div className="h-32 mt-2"><ResponsiveContainer><AreaChart data={st.hypsometric}><CartesianGrid {...GRID} /><XAxis dataKey="area_pct" {...AX} unit="%" tickFormatter={(v) => Math.round(v) + ''} /><YAxis {...AX} width={34} domain={['dataMin', 'dataMax']} tickFormatter={(v) => Math.round(v) + ''} /><Tooltip {...TIP} formatter={(v: any) => [fmt(v) + ' m', 'Elevation']} labelFormatter={(v) => `${fmt(v, 0)}% of area above`} /><Area dataKey="elevation" stroke={COL.steel} fill={COL.steel} fillOpacity={0.25} /></AreaChart></ResponsiveContainer></div>
          <div className="text-[11px] text-fg-faint">Hypsometric curve · calibrated DEM</div>
        </Card>
        <Card className="col-span-12 md:col-span-6 lg:col-span-4" title="Buildings">
          <div className="grid grid-cols-3 gap-3"><Stat label="Detected" value={st.buildings.count} /><Stat label="Avg height" value={fmt(st.buildings.mean_height)} unit="m" /><Stat label="Tallest" value={st.buildings.tallest ?? '-'} sub={st.buildings.tallest ? `${fmt(st.buildings.max_height)} m` : ''} /></div>
          <div className="h-32 mt-2">{bh.length ? <ResponsiveContainer><BarChart data={bh}><XAxis dataKey="id" {...AX} interval={1} /><YAxis {...AX} width={28} /><Tooltip {...TIP} formatter={(v: any) => [fmt(v) + ' m', 'Height']} labelFormatter={(l) => `B-${l}`} /><Bar dataKey="h" radius={[2, 2, 0, 0]}>{bh.map((b, i) => <Cell key={i} fill={b.h > 20 ? COL.amber : COL.steel} />)}</Bar></BarChart></ResponsiveContainer> : <div className="text-sm text-fg-faint pt-8 text-center">No buildings detected for this project.</div>}</div>
        </Card>
        <Card className="col-span-12 lg:col-span-4" title="Average slope">
          <div className="grid grid-cols-3 gap-3"><Stat label="Mean" value={fmt(st.slope.mean)} unit="°" /><Stat label="Max" value={fmt(st.slope.max)} unit="°" /><Stat label="Steep >25°" value={fmt(st.slope.steep_pct)} unit="%" /></div>
          <div className="h-32 mt-2"><ResponsiveContainer><BarChart data={st.slope.classes.map((c) => ({ n: `${c.min}-${c.max >= 90 ? '90' : c.max}°`, p: c.pct }))}><CartesianGrid {...GRID} /><XAxis dataKey="n" {...AX} /><YAxis {...AX} width={28} unit="%" /><Tooltip {...TIP} formatter={(v: any) => [fmt(v) + '%', 'Area']} /><Bar dataKey="p" fill={COL.ok} radius={[2, 2, 0, 0]} /></BarChart></ResponsiveContainer></div>
        </Card>
        <Card className="col-span-12 lg:col-span-4" title="Recent analysis"><RecentList /></Card>
        <Card className="col-span-12 lg:col-span-4" title="Live location news" right={<DemoBadge label="Demo news feed" />} pad={false}>
          <div className="divide-y divide-ink-soft">{(news?.articles ?? []).slice(0, 4).map((a: any) => (
            <button key={a.id} onClick={() => s.go('news')} className="block w-full text-left px-3.5 py-2 hover:bg-ink-raised"><div className="flex items-center gap-2 text-[11px] text-fg-faint"><Badge>{a.category}</Badge><span>{a.date}</span></div><div className="text-sm mt-0.5 leading-snug">{a.headline}</div></button>))}
            {!news && <div className="p-4 text-sm text-fg-muted"><Spinner /> Loading…</div>}</div>
        </Card>
        <Card className="col-span-12 lg:col-span-4" title="AI assistant" right={<Sparkles size={14} className="text-steel" />}><QuickAsk /></Card>
      </div>
    </div>
  )
}
