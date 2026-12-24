import { useEffect, useRef, useState } from 'react'
import { Check, FileImage, Plus, Trash2, Upload } from 'lucide-react'
import { api } from '../../api/client'
import { useApp } from '../../store/useApp'
import { Badge, Btn, Modal, Row, Spinner, cx } from '../ui'
import { fmt } from '../../lib/geo'

const DIRS = ['Nadir', 'North', 'South', 'East', 'West', 'Unknown']
interface Pick { file: File; direction: string; preview: string | null }
const isTif = (f: File) => /\.tiff?$/i.test(f.name)
const mkPick = (file: File, direction: string): Pick => ({ file, direction, preview: isTif(file) ? null : URL.createObjectURL(file) })
const size = (b: number) => (b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.round(b / 1e3)} KB`)

function Thumb({ p, label }: { p: Pick; label?: string }) {
  return p.preview ? <img src={p.preview} alt={label ?? p.file.name} className="w-20 h-20 object-cover rounded border border-ink-line" /> : <div className="w-20 h-20 rounded border border-ink-line flex flex-col items-center justify-center text-[10px] text-fg-faint bg-ink"><FileImage size={20} />GeoTIFF</div>
}

export function NewAnalysis() {
  const s = useApp(); const open = s.newAnalysisOpen
  const [primary, setPrimary] = useState<Pick | null>(null); const [extra, setExtra] = useState<(Pick | null)[]>([null, null, null])
  const [busy, setBusy] = useState(false); const [proj, setProj] = useState<any>(null); const [mode, setMode] = useState<'demo_replay' | 'estimate'>('estimate'); const [err, setErr] = useState('')
  const [caps, setCaps] = useState<any>(null)
  const pInput = useRef<HTMLInputElement>(null); const eInput = useRef<HTMLInputElement>(null); const slot = useRef(0); const [drag, setDrag] = useState(false)
  useEffect(() => { if (open) api.capabilities().then((c) => setCaps(c.depth_estimation)).catch(() => setCaps(null)) }, [open])
  useEffect(() => { if (!open) { setPrimary(null); setExtra([null, null, null]); setProj(null); setErr(''); setBusy(false) } }, [open])
  const close = () => s.set({ newAnalysisOpen: false })
  const valid = (f: File) => /\.(png|jpe?g|tiff?)$/i.test(f.name)
  const onPrimary = (f?: File) => { if (!f) return; if (!valid(f)) return setErr('Unsupported file type. Use PNG, JPG or GeoTIFF.'); setErr(''); setProj(null); setPrimary(mkPick(f, 'Nadir')) }
  const onExtra = (f?: File) => { if (!f) return; if (!valid(f)) return setErr('Unsupported file type for additional view.'); setErr(''); setProj(null); setExtra((e) => e.map((x, i) => (i === slot.current ? mkPick(f, 'Unknown') : x))) }
  const upload = async () => {
    if (!primary) return; setBusy(true); setErr('')
    try {
      const fd = new FormData(); fd.append('primary', primary.file); fd.append('primary_direction', primary.direction)
      const adds = extra.filter(Boolean) as Pick[]; adds.forEach((a) => fd.append('additional', a.file)); fd.append('directions', JSON.stringify(adds.map((a) => a.direction)))
      setProj(await api.upload(fd)); s.refreshProjects()
    } catch (e: any) { setErr(e.message) } finally { setBusy(false) }
  }
  const start = async () => { close(); await s.startProcessing(proj.id, mode) }
  const pf = proj?.files?.find((f: any) => f.role === 'primary')
  return (
    <Modal open={open} onClose={close} title="New analysis" width="max-w-3xl">
      <input ref={pInput} type="file" hidden accept=".png,.jpg,.jpeg,.tif,.tiff" onChange={(e) => { onPrimary(e.target.files?.[0]); e.target.value = '' }} />
      <input ref={eInput} type="file" hidden accept=".png,.jpg,.jpeg,.tif,.tiff" onChange={(e) => { onExtra(e.target.files?.[0]); e.target.value = '' }} />
      <div className="grid md:grid-cols-2 gap-5">
        <div>
          <div className="h-cond text-xs uppercase tracking-wider text-fg-faint mb-1.5">Primary image</div>
          {!primary ? (
            <div onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)} onDrop={(e) => { e.preventDefault(); setDrag(false); onPrimary(e.dataTransfer.files[0]) }} onClick={() => pInput.current?.click()}
              className={cx('border-2 border-dashed rounded-lg p-8 text-center cursor-pointer transition-colors', drag ? 'border-steel bg-steel/10' : 'border-ink-line hover:border-steel/60')} role="button" tabIndex={0} onKeyDown={(e) => e.key === 'Enter' && pInput.current?.click()}>
              <Upload className="mx-auto text-steel" /><div className="mt-2 font-medium">Upload Image</div><div className="text-xs text-fg-muted mt-1">PNG, JPG/JPEG or GeoTIFF</div>
            </div>
          ) : (
            <div className="flex gap-3 border border-ink-line rounded p-2"><Thumb p={primary} /><div className="min-w-0 flex-1 text-sm"><div className="truncate font-medium">{primary.file.name}</div><div className="text-xs text-fg-muted">{size(primary.file.size)}</div>
              <select className="mt-1" value={primary.direction} onChange={(e) => setPrimary({ ...primary, direction: e.target.value })} aria-label="Primary viewing direction">{DIRS.map((d) => <option key={d}>{d}</option>)}</select>
              <div className="mt-1"><button className="text-xs text-bad hover:underline" onClick={() => { setPrimary(null); setProj(null) }}>Remove</button></div></div></div>
          )}
          <div className="h-cond text-xs uppercase tracking-wider text-fg-faint mt-4 mb-1.5">Additional views (optional)</div>
          <div className="space-y-2">{extra.map((p, i) => p ? (
            <div key={i} className="flex gap-2 border border-ink-line rounded p-2"><Thumb p={p} /><div className="min-w-0 flex-1 text-sm"><div className="truncate">{p.file.name}</div><select value={p.direction} onChange={(e) => setExtra((x) => x.map((q, j) => (j === i && q ? { ...q, direction: e.target.value } : q)))} aria-label="Viewing direction">{DIRS.map((d) => <option key={d}>{d}</option>)}</select></div>
              <button aria-label="Delete view" className="text-fg-faint hover:text-bad self-start" onClick={() => setExtra((x) => x.map((q, j) => (j === i ? null : q)))}><Trash2 size={14} /></button></div>
          ) : <Btn key={i} size="sm" className="w-full justify-start" disabled={!primary} onClick={() => { slot.current = i; eInput.current?.click() }}><Plus size={13} />Add additional view</Btn>)}</div>
          <div className="text-[11px] text-fg-faint mt-2">The primary image drives the DSM. Additional views appear as supplementary views in 2D and 3D.</div>
        </div>
        <div>
          <div className="h-cond text-xs uppercase tracking-wider text-fg-faint mb-1.5">Input details</div>
          {!proj ? <div className="border border-ink-line rounded p-3 text-sm text-fg-muted min-h-[120px]">{primary ? 'Press “Upload and inspect” to read the file metadata.' : 'Choose a primary image to begin.'}</div> : (
            <div className="border border-ink-line rounded p-3">
              <Row k="Filename" v={<span className="truncate max-w-[200px] inline-block align-bottom">{pf.filename}</span>} /><Row k="Resolution" v={`${pf.width} × ${pf.height} px`} /><Row k="Format" v={pf.format} /><Row k="CRS" v={pf.crs ?? 'not available'} />
              <Row k="Geographic bounds" v={pf.bounds ? `${fmt(pf.bounds.south, 4)}–${fmt(pf.bounds.north, 4)} N` : 'not georeferenced'} /><Row k="Views" v={`${proj.files.length} (${proj.files.length - 1} additional)`} />
              {!pf.bounds && <div className="text-xs text-warn mt-1">No georeference: demo coordinates and a 2 m/px GSD will be assumed.</div>}
            </div>
          )}
          <div className="h-cond text-xs uppercase tracking-wider text-fg-faint mt-4 mb-1.5">Processing mode</div>
          <div className="space-y-2">
            {([['estimate', caps?.trained_model_active ? `Depth model: ${caps.model_id}` : 'Brightness placeholder (NOT a depth model)', caps?.trained_model_active ? 'A pretrained monocular depth network estimates a relative surface from your image. Scale is assumed until you add GCPs. Works best on top-down (nadir) imagery.' : 'Turns bright pixels into high ground. It does not reconstruct the scene, so results on a photo are meaningless. Start the backend with DEPTH_BACKEND=model for real depth estimation.'], ['demo_replay', 'Demo replay (synthetic products)', 'Attaches the pre-generated demo depth, DSM and buildings to this project. Fastest way to see every feature.']] as const).map(([v, t, d]) => (
              <label key={v} className={cx('flex gap-2 p-2 rounded border cursor-pointer', mode === v ? 'border-steel bg-steel/10' : 'border-ink-line')}><input type="radio" name="mode" checked={mode === v} onChange={() => setMode(v)} className="mt-1" /><div><div className="text-sm font-medium">{t}</div><div className="text-xs text-fg-muted">{d}</div></div></label>))}
          </div>
        </div>
      </div>
      {err && <div className="text-sm text-bad mt-3">{err}</div>}
      <div className="flex items-center justify-between mt-5 pt-3 border-t border-ink-line">
        <Btn variant="ghost" onClick={() => { close(); s.loadDemo() }}>Or load the demo scene</Btn>
        <div className="flex gap-2"><Btn onClick={close}>Cancel</Btn>{!proj ? <Btn variant="primary" disabled={!primary || busy} onClick={upload}>{busy ? <Spinner /> : <Upload size={14} />}Upload and inspect</Btn> : <Btn variant="primary" onClick={start}><Check size={14} />Start processing</Btn>}</div>
      </div>
    </Modal>
  )
}

export function ProcessingOverlay() {
  const s = useApp(); const p = s.pipeline; if (!s.processing || !p) return null
  return (
    <div className="fixed inset-0 z-[60] bg-black/70 flex items-center justify-center p-4">
      <div className="w-full max-w-xl bg-ink-panel border border-ink-line rounded-lg shadow-2xl p-5" role="status" aria-live="polite">
        <div className="flex items-center justify-between"><h2 className="h-cond text-xl font-semibold">Processing pipeline</h2><Badge tone="steel">{p.mode.replace('_', ' ')}</Badge></div>
        <div className="h-2 rounded bg-ink mt-3 overflow-hidden border border-ink-line"><div className="h-full bg-steel transition-all duration-500 progress-run" style={{ width: `${Math.max(p.progress, 4)}%` }} /></div>
        <div className="text-xs text-fg-muted mt-1 num">{Math.round(p.progress)}%</div>
        <ul className="mt-3 space-y-1.5 max-h-[46vh] overflow-auto pr-1">{p.stages.map((g) => (
          <li key={g.id} className="flex items-start gap-2 text-sm"><span className="w-4 mt-0.5 text-center">{g.state === 'done' ? <span className="text-ok">✓</span> : g.state === 'running' ? <Spinner size={13} /> : g.state === 'error' ? <span className="text-bad">✕</span> : <span className="text-fg-faint">·</span>}</span>
            <div className="min-w-0"><div className={g.state === 'pending' ? 'text-fg-faint' : ''}>{g.label}</div>{g.detail && g.state !== 'pending' && <div className="text-xs text-fg-muted truncate">{g.detail}</div>}</div></li>))}</ul>
        {p.error && <div className="text-sm text-bad mt-3">{p.error}</div>}
      </div>
    </div>
  )
}
