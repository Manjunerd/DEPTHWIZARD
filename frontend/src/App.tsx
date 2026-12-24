import { useEffect } from 'react'
import { BarChart3, Boxes, Database, Download, GalleryHorizontal, Home, LayoutDashboard, Map as MapIcon, Newspaper, Settings, Sparkles, Box } from 'lucide-react'
import { Page, useApp } from './store/useApp'
import { Dashboard, Logo } from './components/pages/Dashboard'
import { Workspace } from './components/pages/Workspace'
import { NewAnalysis, ProcessingOverlay } from './components/pages/NewAnalysis'
import { Datasets } from './components/pages/Datasets'
import { Assistant } from './components/pages/Assistant'
import { Accuracy } from './components/pages/Accuracy'
import { TimeSeries } from './components/pages/TimeSeries'
import { News } from './components/pages/News'
import { ExportPage } from './components/pages/Export'
import { SettingsPage } from './components/pages/Settings'
import { DemoBadge, Spinner, cx } from './components/ui'

const NAV: { id: Page; label: string; icon: any }[] = [
  { id: 'dashboard', label: 'Dashboard', icon: Home }, { id: 'workspace', label: 'Workspace', icon: LayoutDashboard }, { id: 'viewer2d', label: '2D Viewer', icon: MapIcon }, { id: 'viewer3d', label: '3D Viewer', icon: Box },
  { id: 'datasets', label: 'Datasets', icon: Database }, { id: 'assistant', label: 'AI Assistant', icon: Sparkles }, { id: 'accuracy', label: 'Accuracy', icon: BarChart3 },
  { id: 'timeseries', label: 'Time Series', icon: GalleryHorizontal }, { id: 'news', label: 'News', icon: Newspaper }, { id: 'export', label: 'Export', icon: Download }, { id: 'settings', label: 'Settings', icon: Settings },
]

export default function App() {
  const s = useApp()
  useEffect(() => { s.init() }, []) // eslint-disable-line
  const active = s.page === 'workspace' ? (s.layout === '2d' ? 'viewer2d' : s.layout === '3d' ? 'viewer3d' : 'workspace') : s.page
  const view = {
    dashboard: <Dashboard />, workspace: <Workspace />, viewer2d: <Workspace />, viewer3d: <Workspace />, datasets: <Datasets />, assistant: <Assistant />, accuracy: <Accuracy />, timeseries: <TimeSeries />, news: <News />, export: <ExportPage />, settings: <SettingsPage />,
  }[s.page]
  return (
    <div className="h-full flex">
      <nav className="w-[184px] shrink-0 bg-ink-panel border-r border-ink-line flex flex-col" aria-label="Main">
        <button className="flex items-center gap-2.5 px-3.5 py-3 border-b border-ink-line text-left" onClick={() => s.go('dashboard')}><Logo /><div><div className="h-cond font-bold tracking-wide leading-none">DEPTHWIZARD</div><div className="text-[10px] text-fg-faint leading-tight mt-0.5">SIH26175 · ISRO</div></div></button>
        <ul className="flex-1 py-2 overflow-auto">{NAV.map(({ id, label, icon: I }) => (
          <li key={id}><button onClick={() => s.go(id)} aria-current={active === id ? 'page' : undefined} className={cx('w-full flex items-center gap-2.5 px-3.5 py-2 text-sm border-l-2 transition-colors', active === id ? 'border-steel bg-steel/10 text-fg' : 'border-transparent text-fg-muted hover:bg-ink-raised hover:text-fg')}><I size={16} />{label}</button></li>))}</ul>
        <div className="p-3 border-t border-ink-line text-xs space-y-1.5">
          {s.scene ? <><div className="text-fg truncate font-medium">{s.scene.name}</div>{s.scene.is_synthetic && <DemoBadge label="synthetic" />}</> : <div className="text-fg-faint">No scene loaded</div>}
          <div className="flex items-center gap-1.5 text-fg-faint">
            <span className={cx('w-1.5 h-1.5 rounded-full', s.backend === 'ok' ? 'bg-ok' : s.backend === 'down' ? 'bg-bad' : 'bg-warn animate-pulse')} />
            <span>{s.backend === 'ok' ? 'Backend Connected' : s.backend === 'down' ? 'Backend Offline' : 'Checking backend...'}</span>
            {s.backend === 'down' && <button onClick={() => s.checkBackend()} className="underline hover:text-fg ml-0.5" aria-label="Retry backend connection">Retry</button>}
          </div>
        </div>
      </nav>
      <main className="flex-1 min-w-0 relative flex flex-col">
        {s.backend === 'down' && (
          <div role="alert" className="shrink-0 bg-bad/15 border-b border-bad/50 text-[#f0c5c0] text-sm px-4 py-2 flex items-center gap-3">
            <span className="w-1.5 h-1.5 rounded-full bg-bad shrink-0" />
            <span>Backend Offline — the DepthWizard API isn't reachable. Your current view stays as-is, but new actions won't save until it reconnects.</span>
            <button onClick={() => s.checkBackend()} className="ml-auto underline hover:text-white shrink-0">Retry now</button>
          </div>
        )}
        <div className="flex-1 min-h-0 relative">{view}
          {s.loading && <div className="absolute inset-0 z-40 bg-black/50 flex items-center justify-center"><div className="bg-ink-panel border border-ink-line rounded px-5 py-3 flex items-center gap-3"><Spinner size={18} />{s.loading}</div></div>}
        </div>
      </main>
      <NewAnalysis /><ProcessingOverlay />
      {s.toast && <div role="status" className={cx('fixed bottom-10 left-1/2 -translate-x-1/2 z-[70] px-4 py-2 rounded border shadow-xl text-sm max-w-[80vw]', s.toast.kind === 'error' ? 'bg-[#3a2321] border-bad text-[#f0c5c0]' : s.toast.kind === 'ok' ? 'bg-[#22332a] border-ok/60' : 'bg-ink-panel border-ink-line')}>{s.toast.msg}</div>}
    </div>
  )
}
