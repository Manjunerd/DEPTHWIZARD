import { describe, it, expect, vi, beforeAll } from 'vitest'
import { render, screen, waitFor, fireEvent, act } from '@testing-library/react'
vi.mock('../src/components/viewer/Viewer3D', () => ({ Viewer3D: () => <div data-testid="viewer3d" /> }))
import App from '../src/App'
import { useApp, MODE_LABEL } from '../src/store/useApp'

const st = () => useApp.getState()
const wf = (fn: () => any, t = 30000) => waitFor(fn, { timeout: t, interval: 100 })

describe('DepthWizard end-to-end UI journey (against the live API)', () => {
  beforeAll(() => { render(<App />) })

  it('shows the landing state and loads the demo scene', async () => {
    await wf(() => expect(st().backend).toBe('ok'))
    const btn = await screen.findByRole('button', { name: /load demo scene/i }); fireEvent.click(btn)
    await wf(() => expect(st().scene?.name).toBe('Nandipur Test Region'))
    expect(st().page).toBe('workspace'); expect(st().buildings.length).toBe(28); expect(st().dem?.data.length).toBe(512 * 512)
    await screen.findByText(/2D · RGB/)
  })

  it('every view mode changes the displayed 2D layer', async () => {
    const seen = new Set<string>()
    for (const m of ['rgb', 'depth', 'elevation', 'dsm', 'slope', 'contours', 'hillshade', 'confidence', 'buildings'] as const) {
      act(() => st().setViewMode(m)); await screen.findByText(new RegExp(`2D · ${MODE_LABEL[m]}`))
      const imgs = Array.from(document.querySelectorAll('img')).map((i) => i.getAttribute('src') || ''); seen.add(imgs.find((s) => s.includes('/api/')) ?? '')
    }
    expect(seen.size).toBeGreaterThanOrEqual(7) // rgb, depth, elevation, dsm, slope, hillshade(x2 shared), confidence
    expect(st().overlays.contours || st().terrain.contours).toBe(true) // contours mode switches contour overlays on
    act(() => st().setViewMode('rgb'))
  })

  it('click a building -> height, then a different building updates', async () => {
    const [b1, b2] = [st().buildings.find((b) => b.id === 'B-014')!, st().buildings.find((b) => b.id === 'B-021')!]
    await act(async () => { await st().mapClick(b1.centroid[0], b1.centroid[1]) })
    await wf(() => expect(st().selection.info).not.toBeNull()); expect(st().selection.buildingId).toBe('B-014')
    await screen.findByText(/BUILDING B-014/); expect(screen.getAllByText(new RegExp(b1.height.toFixed(1))).length).toBeGreaterThan(0)
    await act(async () => { await st().mapClick(b2.centroid[0], b2.centroid[1]) }); await wf(() => expect(st().selection.buildingId).toBe('B-021')); await screen.findByText(/BUILDING B-021/)
  })

  it('slope + elevation readout on open ground', async () => {
    await act(async () => { await st().mapClick(300, 1700) }); await wf(() => expect(st().selection.info).not.toBeNull())
    const i = st().selection.info!; expect(i.slope_deg).toBeGreaterThan(0); expect(i.elevation).toBeGreaterThan(100)
    await screen.findByText(/Slope class/)
  })

  it('point / distance / area / height measurements', async () => {
    const n0 = st().measurements.length
    act(() => st().setTool('point')); await act(async () => { await st().mapClick(500, 500) })
    act(() => st().setTool('distance')); await act(async () => { await st().mapClick(400, 400); await st().mapClick(800, 700) })
    act(() => st().setTool('area')); await act(async () => { await st().mapClick(100, 100); await st().mapClick(300, 100); await st().mapClick(300, 300); await st().finishArea() })
    act(() => st().setTool('height')); await act(async () => { await st().mapClick(1200, 1200); await st().mapClick(1210, 1210) })
    await wf(() => expect(st().measurements.length).toBe(n0 + 4))
    const ms = st().measurements.slice(-4); expect(ms.map((m) => m.type)).toEqual(['point', 'distance', 'area', 'height'])
    expect(ms[1].result.distance_m).toBeCloseTo(500, 0); expect(ms[2].result.area_m2).toBeCloseTo(20000, 0)
    act(() => st().set({ rightTab: 'measure' })); await screen.findAllByText(/Distance: /); await screen.findAllByText(/Height difference/)
    act(() => st().setTool('select'))
  })

  it('GCP add -> wrong value degrades calibration -> removal restores it', async () => {
    const good = st().scene!.calibration; expect(good.status).toBe('calibrated'); const mean0 = st().scene!.stats.dem.mean
    let ok = false; await act(async () => { ok = await st().submitGcp({ lat: 17.98, lon: 79.59, elevation: 420, label: 'BAD' }) }); expect(ok).toBe(true)
    await wf(() => expect(st().scene!.calibration.pending).toBe(true))
    await act(async () => { await st().recalibrate() }); await wf(() => expect(st().scene!.calibration.status).toBe('poor_fit'))
    expect(st().scene!.stats.dem.mean).not.toBeCloseTo(mean0, 0)
    const bad = st().gcps.find((g) => g.label === 'BAD')!
    await act(async () => { await st().removeGcp(bad.id); await st().recalibrate() }); await wf(() => expect(st().scene!.calibration.status).toBe('calibrated'))
    expect(st().scene!.stats.dem.mean).toBeCloseTo(mean0, 2)
  })

  it('contour interval + sun controls', async () => {
    const c10 = st().contours!.count; await act(async () => { await st().setContourInterval(5) }); expect(st().contours!.count).toBeGreaterThan(c10)
    await act(async () => { await st().setContourInterval(20) }); expect(st().contours!.count).toBeLessThan(c10)
    await act(async () => { await st().fetchSun('2026-12-21') }); expect(st().sun.samples.length).toBeGreaterThan(50); expect(st().sun.sunrise).toBeTruthy()
  })

  it('all pages render their content', async () => {
    const pages: [any, RegExp][] = [['dashboard', /Elevation statistics/], ['datasets', /Dataset manager/], ['assistant', /Scene assistant/], ['accuracy', /Demo \/ Synthetic Evaluation/], ['timeseries', /Time series/],
      ['news', /Location news/], ['export', /Analysis report/], ['settings', /Coordinate format/]]
    for (const [p, re] of pages) { act(() => st().go(p)); await screen.findByText(re, {}, { timeout: 15000 }) }
    act(() => st().go('news')); await screen.findByText(/Landslide watch/i, {}, { timeout: 15000 })
    act(() => st().go('timeseries')); await screen.findAllByText(/Excavation|New construction/i, {}, { timeout: 15000 })
  })

  it('assistant answers from scene data', async () => {
    act(() => st().go('assistant'))
    await act(async () => { await st().sendChat('What is the highest point?'); await st().sendChat('Which building is tallest?'); await st().sendChat('what is the height of building B-014?') })
    const a = st().chat.filter((m) => m.role === 'assistant').map((m) => m.text)
    expect(a[0]).toMatch(/highest terrain point is 3\d\d\.\d m/); expect(a[1]).toMatch(/B-0\d\d/); expect(a[2]).toMatch(/B-014/)
    expect(new Set(a).size).toBe(3)
  })

  it('workspace tabs all render', async () => {
    act(() => st().go('workspace'))
    for (const t of ['inspect', 'measure', 'layers', 'terrain', 'sun', 'gcp', 'ask']) { act(() => st().set({ rightTab: t })); await new Promise((r) => setTimeout(r, 50)) }
    act(() => st().set({ rightTab: 'terrain' })); await screen.findByText(/Visualization only/); act(() => st().set({ rightTab: 'sun' })); await screen.findByText(/Simulated sun illumination/)
    act(() => st().set({ rightTab: 'gcp' })); await screen.findByText(/Ground control points/); act(() => st().set({ rightTab: 'ask' })); await screen.findAllByText(/Ask about this image/)
  })
})
