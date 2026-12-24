import { ReactNode, useEffect } from 'react'
import { X, FlaskConical, Loader2 } from 'lucide-react'
import type { Legend } from '../../api/types'
import { legendGradient } from '../../lib/geo'

export const cx = (...a: (string | false | null | undefined)[]) => a.filter(Boolean).join(' ')

export function Card({ title, right, children, className, pad = true }: { title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string; pad?: boolean }) {
  return (
    <section className={cx('bg-ink-panel border border-ink-line rounded-md shadow-panel min-w-0', className)}>
      {(title || right) && (
        <header className="flex items-center justify-between px-3.5 py-2 border-b border-ink-soft">
          <h3 className="h-cond text-[13px] font-semibold uppercase tracking-wider text-fg-muted">{title}</h3>
          {right}
        </header>
      )}
      <div className={pad ? 'p-3.5' : ''}>{children}</div>
    </section>
  )
}

export function Btn({ children, onClick, variant = 'default', size = 'md', disabled, title, className, active, type }: {
  children: ReactNode; onClick?: (e: any) => void; variant?: 'default' | 'primary' | 'ghost' | 'danger'; size?: 'sm' | 'md' | 'lg'; disabled?: boolean; title?: string; className?: string; active?: boolean; type?: 'button' | 'submit'
}) {
  const v = {
    default: 'bg-ink-raised hover:bg-ink-hover border-ink-line text-fg',
    primary: 'bg-steel text-[#10202c] hover:bg-steel-strong border-steel font-semibold',
    ghost: 'bg-transparent hover:bg-ink-raised border-transparent text-fg-muted hover:text-fg',
    danger: 'bg-transparent hover:bg-bad/15 border-bad/50 text-bad',
  }[variant]
  const sz = { sm: 'px-2 py-1 text-xs gap-1', md: 'px-3 py-1.5 text-sm gap-1.5', lg: 'px-5 py-3 text-base gap-2' }[size]
  return (
    <button type={type ?? 'button'} title={title} disabled={disabled} onClick={onClick}
      className={cx('inline-flex items-center justify-center rounded border transition-colors select-none disabled:opacity-40 disabled:cursor-not-allowed', v, sz, active && 'ring-1 ring-amber bg-ink-hover', className)}>
      {children}
    </button>
  )
}

export function Badge({ children, tone = 'muted', className }: { children: ReactNode; tone?: 'muted' | 'steel' | 'amber' | 'ok' | 'bad'; className?: string }) {
  const t = { muted: 'text-fg-muted border-ink-line', steel: 'text-steel border-steel/50', amber: 'text-amber border-amber/50 bg-amber/10', ok: 'text-ok border-ok/40', bad: 'text-bad border-bad/50' }[tone]
  return <span className={cx('inline-flex items-center gap-1 px-1.5 py-0.5 rounded border text-[11px] h-cond uppercase tracking-wide whitespace-nowrap', t, className)}>{children}</span>
}
export const DemoBadge = ({ label = 'Synthetic demo data' }: { label?: string }) => <Badge tone="amber"><FlaskConical size={11} />{label}</Badge>

export function Stat({ label, value, unit, sub, tone }: { label: string; value: ReactNode; unit?: string; sub?: ReactNode; tone?: 'ok' | 'warn' | 'bad' }) {
  return (
    <div className="min-w-0">
      <div className="text-[11px] uppercase tracking-wider text-fg-faint h-cond truncate">{label}</div>
      <div className={cx('text-xl leading-tight font-semibold num', tone === 'ok' && 'text-ok', tone === 'warn' && 'text-warn', tone === 'bad' && 'text-bad')}>
        {value}{unit && <span className="text-sm text-fg-muted font-normal ml-1">{unit}</span>}
      </div>
      {sub && <div className="text-xs text-fg-muted truncate">{sub}</div>}
    </div>
  )
}

export function Segmented<T extends string | number>({ value, options, onChange, size = 'md', className }: { value: T; options: { value: T; label: ReactNode; title?: string }[]; onChange: (v: T) => void; size?: 'sm' | 'md'; className?: string }) {
  return (
    <div className={cx('inline-flex rounded border border-ink-line overflow-hidden bg-ink', className)}>
      {options.map((o) => (
        <button key={String(o.value)} title={o.title} onClick={() => onChange(o.value)}
          className={cx('transition-colors border-r border-ink-line last:border-r-0', size === 'sm' ? 'px-2 py-1 text-xs' : 'px-3 py-1.5 text-sm', o.value === value ? 'bg-steel/20 text-steel-strong' : 'text-fg-muted hover:bg-ink-raised hover:text-fg')}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function Slider({ label, value, min, max, step = 1, onChange, format, note }: { label: string; value: number; min: number; max: number; step?: number; onChange: (v: number) => void; format?: (v: number) => string; note?: string }) {
  return (
    <label className="block">
      <div className="flex justify-between text-xs mb-0.5"><span className="text-fg-muted">{label}</span><span className="num text-fg">{format ? format(value) : value}</span></div>
      <input type="range" className="w-full" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} />
      {note && <div className="text-[11px] text-fg-faint">{note}</div>}
    </label>
  )
}

export function Toggle({ label, checked, onChange, hint }: { label: string; checked: boolean; onChange: (v: boolean) => void; hint?: string }) {
  return (
    <label className="flex items-center justify-between gap-3 py-1 cursor-pointer text-sm" title={hint}>
      <span className="text-fg">{label}</span>
      <span className={cx('relative inline-block w-8 h-[18px] rounded-full transition-colors border', checked ? 'bg-steel/40 border-steel' : 'bg-ink border-ink-line')}>
        <input type="checkbox" className="sr-only" checked={checked} onChange={(e) => onChange(e.target.checked)} />
        <span className={cx('absolute top-[2px] w-3 h-3 rounded-full transition-all', checked ? 'left-[16px] bg-steel-strong' : 'left-[2px] bg-fg-faint')} />
      </span>
    </label>
  )
}

export function Modal({ open, title, onClose, children, width = 'max-w-lg' }: { open: boolean; title: string; onClose: () => void; children: ReactNode; width?: string }) {
  useEffect(() => { if (!open) return; const h = (e: KeyboardEvent) => e.key === 'Escape' && onClose(); window.addEventListener('keydown', h); return () => window.removeEventListener('keydown', h) }, [open, onClose])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4" onMouseDown={onClose}>
      <div className={cx('w-full bg-ink-panel border border-ink-line rounded-lg shadow-2xl max-h-[90vh] flex flex-col', width)} onMouseDown={(e) => e.stopPropagation()} role="dialog" aria-label={title}>
        <header className="flex items-center justify-between px-4 py-3 border-b border-ink-line"><h2 className="h-cond text-lg font-semibold">{title}</h2><button onClick={onClose} className="text-fg-muted hover:text-fg" aria-label="Close"><X size={18} /></button></header>
        <div className="p-4 overflow-auto">{children}</div>
      </div>
    </div>
  )
}

export function LegendBar({ legend, className }: { legend?: Legend; className?: string }) {
  if (!legend) return null
  const f = (v: number) => (Math.abs(v) >= 100 ? v.toFixed(0) : v.toFixed(v % 1 ? 1 : 0))
  return (
    <div className={cx('bg-ink/85 backdrop-blur-sm border border-ink-line rounded px-2.5 py-1.5 text-[11px] w-56', className)}>
      <div className="text-fg-muted mb-1 truncate">{legend.label}</div>
      <div className="h-2.5 rounded-sm border border-ink-line/60" style={{ background: legendGradient(legend.stops) }} />
      <div className="flex justify-between mt-0.5 num text-fg">
        {legend.ticks ? legend.ticks.map((t, i) => <span key={i}>{t}</span>) : <><span>{f(legend.min)}{legend.unit && ` ${legend.unit}`}</span><span>{f((legend.min + legend.max) / 2)}</span><span>{f(legend.max)}{legend.unit && ` ${legend.unit}`}</span></>}
      </div>
    </div>
  )
}

export const Spinner = ({ size = 16 }: { size?: number }) => <Loader2 size={size} className="animate-spin" />

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="flex flex-col items-center justify-center text-center gap-3 py-16 text-fg-muted"><div className="h-cond text-xl text-fg">{title}</div>{children}</div>
}

export function Row({ k, v, mono }: { k: ReactNode; v: ReactNode; mono?: boolean }) {
  return <div className="flex justify-between gap-3 py-[3px] text-sm border-b border-ink-soft/60 last:border-0"><span className="text-fg-muted">{k}</span><span className={cx('text-right num', mono && 'font-mono text-xs')}>{v}</span></div>
}
