import { useEffect, useState } from 'react'
import { MapPin, Newspaper } from 'lucide-react'
import { api } from '../../api/client'
import { useApp } from '../../store/useApp'
import { Badge, Btn, DemoBadge, Spinner, cx } from '../ui'
import { NoScene } from './Dashboard'
import { fmtLat, fmtLon, lonLatToXY } from '../../lib/geo'

const TONE: Record<string, string> = { Disaster: 'text-bad border-bad/50', Weather: 'text-steel border-steel/50', Infrastructure: 'text-amber border-amber/50', Environment: 'text-ok border-ok/50', Government: 'text-fg-muted border-ink-line', 'Local events': 'text-steel-strong border-steel/40' }

export function News() {
  const s = useApp(); const [d, setD] = useState<any>(null); const [cat, setCat] = useState('All'); const [open, setOpen] = useState<string | null>(null); const [loading, setLoading] = useState(false)
  useEffect(() => { if (!s.projectId) return; setLoading(true); api.news(s.projectId, cat === 'All' ? undefined : cat).then(setD).catch((e) => s.notify(e.message, 'error')).finally(() => setLoading(false)) }, [s.projectId, cat]) // eslint-disable-line
  if (!s.scene) return <NoScene />
  const locate = (a: any) => { const [x, y] = lonLatToXY(s.scene!, a.coordinates.lon, a.coordinates.lat); s.go('workspace'); s.selectPoint(x, y); setTimeout(() => s.focus('coords', { x, y }), 200) }
  return (
    <div className="h-full overflow-auto p-5 max-w-4xl">
      <div className="flex flex-wrap items-center gap-3"><Newspaper className="text-steel" /><h1 className="h-cond text-2xl font-semibold">Location news</h1><DemoBadge label="Demo news feed" /></div>
      <p className="text-sm text-fg-muted mt-1">Sample articles for the fictional {s.scene.district ?? 'scene'} area, not real news. {d?.provider && <>Provider: <code className="bg-ink-raised px-1 rounded">{d.provider}</code>. </>}A live provider can replace it by implementing <code className="bg-ink-raised px-1 rounded">ExternalApiProvider</code> in the backend.</p>
      {d?.warning && <div className="text-sm text-warn mt-2">{d.warning}</div>}
      <div className="flex flex-wrap gap-1.5 my-4">{['All', ...(d?.categories ?? [])].map((c: string) => <button key={c} onClick={() => setCat(c)} className={cx('px-2.5 py-1 rounded-full border text-sm', cat === c ? 'border-steel bg-steel/20 text-steel-strong' : 'border-ink-line text-fg-muted hover:bg-ink-raised')}>{c}</button>)}</div>
      {loading && !d && <Spinner />}
      <div className="space-y-2.5">{d?.articles.map((a: any) => (
        <article key={a.id} className="bg-ink-panel border border-ink-line rounded-md p-3.5">
          <div className="flex flex-wrap items-center gap-2 text-xs"><span className={cx('px-1.5 py-0.5 rounded border h-cond uppercase tracking-wide', TONE[a.category])}>{a.category}</span><span className="text-fg-muted">{a.source}</span><span className="text-fg-faint">{a.date}</span><span className="text-fg-faint flex items-center gap-1"><MapPin size={11} />{a.location}{a.distance_km !== undefined && ` · ${a.distance_km} km from centre`}</span><Badge tone="amber" className="ml-auto">demo</Badge></div>
          <button className="text-left mt-1.5" onClick={() => setOpen(open === a.id ? null : a.id)} aria-expanded={open === a.id}><h2 className="text-base font-semibold leading-snug hover:text-steel-strong">{a.headline}</h2></button>
          {open === a.id && <div className="mt-2 text-sm text-fg-muted leading-relaxed">{a.summary}<div className="mt-2 flex items-center gap-3 text-xs text-fg-faint num"><span>{fmtLat(a.coordinates.lat)}, {fmtLon(a.coordinates.lon)}</span><Btn size="sm" onClick={() => locate(a)}><MapPin size={12} />Locate on map</Btn></div></div>}
        </article>))}
        {d && d.articles.length === 0 && <div className="text-fg-muted">No articles in this category.</div>}</div>
    </div>
  )
}
