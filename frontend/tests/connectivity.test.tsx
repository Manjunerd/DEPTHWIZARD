import { describe, it, expect, vi, beforeAll, afterEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { act } from 'react'
vi.mock('../src/components/viewer/Viewer3D', () => ({ Viewer3D: () => <div data-testid="viewer3d" /> }))
import App from '../src/App'
import { useApp } from '../src/store/useApp'
import { api } from '../src/api/client'

const st = () => useApp.getState()

describe('Backend connectivity indicator (spec section 28, acceptance Test 10)', () => {
  beforeAll(() => { render(<App />) })

  it('shows "Backend Connected" when the health check succeeds, and loads a scene for the next test', async () => {
    await act(async () => { await st().checkBackend() })
    expect(st().backend).toBe('ok')
    expect(screen.getAllByText('Backend Connected').length).toBeGreaterThan(0)
    await act(async () => { await st().loadProject('demo') })
    expect(st().scene?.id).toBe('demo')
  })

  it('reports "Backend Offline" and a retry action when health checks fail, then recovers on retry', async () => {
    const real = api.health
    // simulate the backend going down: every health check rejects
    ;(api as any).health = () => Promise.reject(new Error('fetch failed'))
    await act(async () => { await st().checkBackend() })
    expect(st().backend).toBe('down')
    expect(screen.getAllByText('Backend Offline').length).toBeGreaterThan(0)
    expect(screen.getAllByText(/Retry/).length).toBeGreaterThan(0)

    // existing scene/selection state must survive a disconnect (spec: "preserve unsaved UI state")
    const sceneBefore = st().scene
    expect(sceneBefore).not.toBeNull()

    // restore the real health check ("restart the backend") and confirm automatic recovery via retry
    ;(api as any).health = real
    await act(async () => { await st().checkBackend() })
    expect(st().backend).toBe('ok')
    expect(screen.getAllByText('Backend Connected').length).toBeGreaterThan(0)
    // reconnecting must not have wiped the loaded scene
    expect(st().scene?.id).toBe(sceneBefore?.id)
  })

  afterEach(() => { (api as any).health = api.health })
})
