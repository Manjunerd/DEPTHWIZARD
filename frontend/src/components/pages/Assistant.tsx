import { useEffect, useRef, useState } from 'react'
import { LocateFixed, Send, Sparkles } from 'lucide-react'
import { useApp } from '../../store/useApp'
import { Badge, Btn, Card } from '../ui'
import { NoScene } from './Dashboard'
import { fmt } from '../../lib/geo'

const START = ['What is the highest point?', 'Which building is tallest?', 'What is the average elevation?', 'What is the slope here?', 'What is the height of building B-014?', 'What are the coordinates of this point?', 'Which areas are steep?', 'What does the depth map show?']

export function Assistant() {
  const s = useApp(); const [q, setQ] = useState(''); const end = useRef<HTMLDivElement>(null); const [busy, setBusy] = useState(false)
  useEffect(() => { end.current?.scrollIntoView({ behavior: 'smooth' }) }, [s.chat.length])
  if (!s.scene) return <NoScene />
  const send = async (t: string) => { if (!t.trim() || busy) return; setQ(''); setBusy(true); await s.sendChat(t); setBusy(false) }
  const locate = (l: any) => {
    if (l.building_id) { s.selectBuilding(l.building_id); s.go('workspace'); setTimeout(() => s.focus('building', { id: l.building_id }), 150) }
    else if (l.x !== undefined) { s.selectPoint(l.x, l.y); s.go('workspace'); setTimeout(() => s.focus('coords', { x: l.x, y: l.y }), 150) }
  }
  const pt = s.selection.point
  return (
    <div className="h-full flex min-h-0">
      <div className="flex-1 flex flex-col min-w-0">
        <div className="px-5 py-3 border-b border-ink-line flex items-center gap-3"><Sparkles size={18} className="text-steel" /><h1 className="h-cond text-xl font-semibold">Scene assistant</h1><Badge tone="amber">Local rule-based · demo</Badge></div>
        <div className="flex-1 overflow-auto p-5 space-y-3">
          {s.chat.length === 0 && <div className="text-fg-muted text-sm max-w-xl">Ask about the loaded scene. Answers are computed from its actual data (elevation, slope, buildings, calibration), not canned text. Select a point or building in the workspace to ask context questions like “what is the slope here?”.</div>}
          {s.chat.map((m, i) => (
            <div key={i} className={m.role === 'user' ? 'flex justify-end' : 'flex'}>
              <div className={m.role === 'user' ? 'max-w-[70%] bg-steel/20 border border-steel/40 rounded-lg px-3 py-2 text-sm' : 'max-w-[80%] bg-ink-panel border border-ink-line rounded-lg px-3 py-2 text-sm leading-relaxed'}>
                {m.text}
                {m.role === 'assistant' && m.locate && (m.locate.building_id || m.locate.x !== undefined) && <div className="mt-2"><Btn size="sm" onClick={() => locate(m.locate)}><LocateFixed size={12} />Show on map</Btn></div>}
                {m.role === 'assistant' && i === s.chat.length - 1 && m.suggestions && <div className="flex flex-wrap gap-1.5 mt-2">{m.suggestions.map((t) => <button key={t} className="text-xs px-2 py-0.5 rounded-full border border-ink-line text-fg-muted hover:bg-ink-raised" onClick={() => send(t)}>{t}</button>)}</div>}
                {m.role === 'assistant' && m.label && <div className="text-[10px] text-fg-faint mt-1.5">{m.label}</div>}
              </div>
            </div>))}
          <div ref={end} />
        </div>
        <form className="p-4 border-t border-ink-line flex gap-2" onSubmit={(e) => { e.preventDefault(); send(q) }}>
          <input type="text" className="flex-1 !py-2" placeholder="Ask about elevation, buildings, slopes, coordinates…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Message" /><Btn type="submit" variant="primary" disabled={busy || !q.trim()}><Send size={14} />Send</Btn>
        </form>
      </div>
      <aside className="w-72 shrink-0 border-l border-ink-line p-4 space-y-4 overflow-auto bg-ink-panel">
        <Card title="Context" pad>
          <div className="text-sm space-y-1.5"><div><span className="text-fg-muted">Scene:</span> {s.scene.name}</div><div><span className="text-fg-muted">Point:</span> {pt ? `${fmt(pt.x, 0)}, ${fmt(pt.y, 0)} m` : 'none selected'}</div><div><span className="text-fg-muted">Building:</span> {s.selection.buildingId ?? 'none'}</div><div><span className="text-fg-muted">View:</span> {s.viewMode}</div></div>
        </Card>
        <div><div className="h-cond text-xs uppercase tracking-wider text-fg-faint mb-2">Try asking</div><div className="space-y-1.5">{START.map((t) => <button key={t} onClick={() => send(t)} className="w-full text-left text-sm px-2.5 py-1.5 rounded border border-ink-line hover:bg-ink-raised">{t}</button>)}</div></div>
      </aside>
    </div>
  )
}
