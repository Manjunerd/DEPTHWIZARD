import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from 'recharts'
import { FlaskConical } from 'lucide-react'
import { api } from '../../api/client'
import { useApp } from '../../store/useApp'
import { Card, Spinner, Stat } from '../ui'
import { AX, COL, GRID, TIP } from '../ui/charts'
import { NoScene } from './Dashboard'
import { fmt } from '../../lib/geo'

export function Accuracy() {
  const s = useApp(); const [a, setA] = useState<any>(null); const [err, setErr] = useState('')
  useEffect(() => { if (!s.projectId) return; setA(null); api.accuracy(s.projectId).then(setA).catch((e) => setErr(e.message)) }, [s.projectId, s.scene?.version])
  if (!s.scene) return <NoScene />
  if (err) return <div className="p-6 text-bad">{err}</div>
  if (!a) return <div className="p-6 text-fg-muted"><Spinner /> Computing metrics…</div>
  if (!a.available) return <div className="p-6 max-w-xl"><h1 className="h-cond text-2xl font-semibold mb-2">Accuracy dashboard</h1><div className="border border-ink-line rounded p-4 text-fg-muted">{a.message}</div></div>
  const m = a.summary, c = a.calibration
  const hist = a.error_histogram.counts.map((n: number, i: number) => ({ e: (a.error_histogram.edges[i] + a.error_histogram.edges[i + 1]) / 2, n }))
  const sc = a.buildings.map((b: any) => ({ ref: b.reference, est: b.estimated, id: b.id }))
  const mx = Math.max(...sc.map((d: any) => Math.max(d.ref, d.est)), 10)
  const gcp = a.gcp_residuals.map((r: any) => ({ id: r.label, r: r.residual }))
  return (
    <div className="h-full overflow-auto p-5 space-y-4">
      <div className="flex flex-wrap items-center gap-3"><h1 className="h-cond text-2xl font-semibold">Accuracy dashboard</h1><span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded border border-amber/60 bg-amber/10 text-amber h-cond uppercase text-sm tracking-wide"><FlaskConical size={14} />{a.label}</span></div>
      <p className="text-sm text-fg-muted max-w-3xl">{a.disclaimer} Metrics update live when you change the GCPs and recalibrate in the workspace.</p>
      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-8 gap-3">
        {[['DSM MAE', fmt(m.mae_m, 2), 'm'], ['DSM RMSE', fmt(m.rmse_m, 2), 'm'], ['Building height MAE', fmt(m.building_height_mae_m, 2), 'm'], ['Building height RMSE', fmt(m.building_height_rmse_m, 2), 'm'], ['Footprint IoU', fmt(m.footprint_iou, 2), ''], ['Mean confidence', fmt(m.confidence_mean * 100, 0), '%'], ['GCP residual RMSE', m.gcp_rmse_m === null ? '-' : fmt(m.gcp_rmse_m, 2), 'm'], ['Registration error', fmt(m.registration_error_m, 2), 'm']].map(([l, v, u]) => (
          <Card key={l as string}><Stat label={l as string} value={v} unit={u as string} /></Card>))}
      </div>
      <div className="grid lg:grid-cols-2 gap-4">
        <Card title="Height error distribution (DSM − reference)"><div className="h-60"><ResponsiveContainer><BarChart data={hist}><CartesianGrid {...GRID} /><XAxis dataKey="e" {...AX} tickFormatter={(v) => fmt(v, 0)} /><YAxis {...AX} width={40} /><Tooltip {...TIP} labelFormatter={(v) => `error ≈ ${fmt(v, 1)} m`} /><ReferenceLine x={0} stroke={COL.muted} /><Bar dataKey="n" name="cells" fill={COL.steel} /></BarChart></ResponsiveContainer></div></Card>
        <Card title="Building height: estimated vs reference"><div className="h-60"><ResponsiveContainer><ScatterChart><CartesianGrid {...GRID} /><XAxis type="number" dataKey="ref" name="Reference" unit=" m" {...AX} domain={[0, Math.ceil(mx)]} /><YAxis type="number" dataKey="est" name="Estimated" unit=" m" {...AX} width={40} domain={[0, Math.ceil(mx)]} /><ZAxis range={[50, 50]} /><Tooltip {...TIP} cursor={{ strokeDasharray: '3 3' }} /><ReferenceLine segment={[{ x: 0, y: 0 }, { x: mx, y: mx }]} stroke={COL.muted} strokeDasharray="4 3" /><Scatter data={sc} fill={COL.amber} /></ScatterChart></ResponsiveContainer></div></Card>
        <Card title="Error by region (MAE)"><div className="h-56"><ResponsiveContainer><BarChart data={a.regions}><CartesianGrid {...GRID} /><XAxis dataKey="region" {...AX} /><YAxis {...AX} width={34} unit=" m" /><Tooltip {...TIP} formatter={(v: any) => [fmt(v, 2) + ' m']} /><Legend wrapperStyle={{ fontSize: 12 }} /><Bar dataKey="mae" name="MAE" fill={COL.steel} /><Bar dataKey="rmse" name="RMSE" fill={COL.amber} /></BarChart></ResponsiveContainer></div></Card>
        <Card title="Calibration: before vs after GCP fit"><div className="h-56"><ResponsiveContainer><BarChart data={[{ n: 'MAE', before: c.mae_before_m, after: c.mae_after_m }, { n: 'RMSE', before: c.rmse_before_m, after: c.rmse_after_m }]}><CartesianGrid {...GRID} /><XAxis dataKey="n" {...AX} /><YAxis {...AX} width={34} unit=" m" /><Tooltip {...TIP} formatter={(v: any) => [fmt(v, 2) + ' m']} /><Legend wrapperStyle={{ fontSize: 12 }} /><Bar dataKey="before" name="Assumed scale (uncalibrated)" fill={COL.bad} /><Bar dataKey="after" name={`GCP-calibrated (${c.status.replace(/_/g, ' ')})`} fill={COL.ok} /></BarChart></ResponsiveContainer></div></Card>
        <Card title="GCP residuals"><div className="h-56"><ResponsiveContainer><BarChart data={gcp}><CartesianGrid {...GRID} /><XAxis dataKey="id" {...AX} /><YAxis {...AX} width={34} unit=" m" /><Tooltip {...TIP} formatter={(v: any) => [fmt(v, 2) + ' m', 'residual']} /><ReferenceLine y={0} stroke={COL.muted} /><Bar dataKey="r">{gcp.map((g: any, i: number) => <Cell key={i} fill={Math.abs(g.r) > 3 ? COL.bad : COL.ok} />)}</Bar></BarChart></ResponsiveContainer></div></Card>
        <Card title="Confidence reliability (error vs confidence)"><div className="h-56"><ResponsiveContainer><LineChart data={a.reliability}><CartesianGrid {...GRID} /><XAxis dataKey="confidence" {...AX} tickFormatter={(v) => fmt(v, 2)} /><YAxis {...AX} width={34} unit=" m" /><Tooltip {...TIP} formatter={(v: any) => [fmt(v, 2) + ' m', 'MAE']} labelFormatter={(v) => `confidence ≈ ${fmt(v, 2)}`} /><Line dataKey="mae" stroke={COL.amber} strokeWidth={2} dot /></LineChart></ResponsiveContainer></div><div className="text-[11px] text-fg-faint">Lower-confidence pixels should carry larger error if confidence is meaningful.</div></Card>
      </div>
    </div>
  )
}
