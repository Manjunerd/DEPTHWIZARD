const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? ''

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try { res = await fetch(BASE + path, init) } catch { throw new Error('Cannot reach the DepthWizard API. Is the backend running on port 8000?') }
  if (!res.ok) {
    let msg = res.statusText
    try { const j = await res.json(); msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail ?? j) } catch { /* ignore */ }
    throw new Error(msg)
  }
  return res.json() as Promise<T>
}
const json = (body: unknown): RequestInit => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
const qs = (o: Record<string, unknown>) => '?' + Object.entries(o).filter(([, v]) => v !== undefined && v !== null).map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join('&')

export const url = (p: string) => BASE + p
export const api = {
  health: () => req<any>('/api/health'),
  capabilities: () => req<any>('/api/capabilities'),
  projects: () => req<{ projects: any[] }>('/api/projects'),
  project: (id: string) => req<any>(`/api/project/${id}`),
  process: (project_id: string, mode: string) => req<any>('/api/process', json({ project_id, mode })),
  upload: (form: FormData) => req<any>('/api/upload', { method: 'POST', body: form }),
  resetProject: (id: string) => req<any>(`/api/project/${id}/reset`, { method: 'POST' }),
  deleteProject: (id: string) => req<any>(`/api/project/${id}`, { method: 'DELETE' }),
  buildings: (pid: string) => req<any>('/api/buildings' + qs({ project_id: pid })),
  vectors: (pid: string) => req<any>('/api/vectors' + qs({ project_id: pid })),
  contours: (pid: string, interval: number) => req<any>('/api/contours' + qs({ project_id: pid, interval })),
  slopePoint: (pid: string, x: number, y: number) => req<any>('/api/slope' + qs({ project_id: pid, x, y })),
  measure: (body: any) => req<any>('/api/measure', json(body)),
  measurements: (pid: string) => req<any>('/api/measurements' + qs({ project_id: pid })),
  deleteMeasurement: (pid: string, id: string) => req<any>(`/api/measurements/${id}` + qs({ project_id: pid }), { method: 'DELETE' }),
  gcps: (pid: string) => req<any>('/api/gcp' + qs({ project_id: pid })),
  addGcp: (body: any) => req<any>('/api/gcp', json(body)),
  deleteGcp: (pid: string, id: string) => req<any>(`/api/gcp/${id}` + qs({ project_id: pid }), { method: 'DELETE' }),
  toggleGcp: (pid: string, id: string, enabled: boolean) => req<any>(`/api/gcp/${id}` + qs({ project_id: pid }), { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ enabled }) }),
  calibrate: (pid: string) => req<any>('/api/calibrate', json({ project_id: pid })),
  shadows: (body: any) => req<any>('/api/shadows', json(body)),
  timeseries: (pid: string) => req<any>('/api/timeseries' + qs({ project_id: pid })),
  chat: (body: any) => req<any>('/api/chat', json(body)),
  caption: (body: any) => req<any>('/api/caption', json(body)),
  news: (pid: string, category?: string) => req<any>('/api/news' + qs({ project_id: pid, category })),
  accuracy: (pid: string) => req<any>('/api/accuracy' + qs({ project_id: pid })),
  datasets: () => req<any>('/api/datasets'),
  loadGamus: (sample_id: string) => req<any>('/api/datasets/gamus/load', json({ sample_id })),
  exportList: () => req<any>('/api/export?format=list'),
  exportUrl: (pid: string, format: string, interval = 10) => BASE + '/api/export' + qs({ project_id: pid, format, interval }),
  grid: async (pid: string, kind: 'dem' | 'dsm', v: number): Promise<Float32Array> => {
    const r = await fetch(BASE + `/api/grid/${pid}/${kind}?v=${v}`); if (!r.ok) throw new Error('grid fetch failed')
    return new Float32Array(await r.arrayBuffer())
  },
}
