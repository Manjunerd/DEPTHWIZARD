import { describe, it, expect, vi, beforeAll } from 'vitest'
import { forwardRef } from 'react'
vi.mock('@react-three/drei', async (orig) => ({ ...(await orig<any>()), Html: () => null, OrbitControls: forwardRef(() => null) }))
import ReactThreeTestRenderer from '@react-three/test-renderer'
import * as THREE from 'three'
import { Content, TerrainSurface } from '../src/components/viewer/Viewer3D'
import { useApp } from '../src/store/useApp'

describe('R3F scene graph (no WebGL)', () => {
  beforeAll(async () => { await useApp.getState().loadProject('demo') })
  it('mounts terrain, buildings, roads, water, trees, contours and markers without errors', async () => {
    useApp.getState().patchTerrain({ contours: true, labels: true }); useApp.getState().selectBuilding('B-014')
    const r = await ReactThreeTestRenderer.create(<Content />)
    const meshes = r.scene.findAllByType('Mesh'); const inst = meshes.filter((m: any) => m.instance.isInstancedMesh)
    expect(meshes.length).toBeGreaterThan(28 + 17) // terrain+proxy, 28 buildings, roads, water
    expect(inst.length).toBe(2); expect(r.scene.findAllByType('Line2').length).toBeGreaterThan(5) // measurements + GCP stems
    expect(r.scene.findAllByType('DirectionalLight').length).toBe(1)
    await ReactThreeTestRenderer.act(async () => { useApp.getState().patchTerrain({ exag: 5, meshRes: 128, smooth: 2, source: 'dsm' }) })
    expect(r.scene.findAllByType('Mesh').filter((m: any) => m.instance.isInstancedMesh).length).toBe(0) // DSM mode bakes buildings/canopy in
    await ReactThreeTestRenderer.act(async () => { useApp.getState().patchTerrain({ source: 'dem', texture: 'grayscale' }); useApp.getState().set({ nav: 'drone' }); useApp.getState().patchSun({ minutes: 7 * 60 }) })
    await r.advanceFrames(5, 0.05); expect(useApp.getState().flight.alt).toBeGreaterThan(100)
    await ReactThreeTestRenderer.act(async () => { useApp.getState().focus('building', { id: 'B-014' }); useApp.getState().set({ nav: 'firstPerson' }) })
    await r.advanceFrames(20, 0.05); await r.unmount()
  })
})


describe('texture regression: photo must actually reach the shader', () => {
  it('builds a fresh material when a texture arrives, instead of mutating one that was compiled without a map', async () => {
    const geo = new THREE.PlaneGeometry(10, 10)
    const r = await ReactThreeTestRenderer.create(<TerrainSurface geometry={geo} tex={null} />)
    const before = (r.scene.children[0].instance as THREE.Mesh).material as THREE.MeshStandardMaterial
    expect(before.map).toBeNull()
    const tex = new THREE.Texture()
    await r.update(<TerrainSurface geometry={geo} tex={tex} />)
    const after = (r.scene.children[0].instance as THREE.Mesh).material as THREE.MeshStandardMaterial
    expect(after).not.toBe(before)          // new material => new shader program that includes USE_MAP
    expect(after.map).toBe(tex)
    expect(after.color.getHexString()).toBe('ffffff')
    // swapping to a different texture (e.g. RGB -> slope layer) also yields a consistent material
    const tex2 = new THREE.Texture()
    await r.update(<TerrainSurface geometry={geo} tex={tex2} />)
    expect(((r.scene.children[0].instance as THREE.Mesh).material as THREE.MeshStandardMaterial).map).toBe(tex2)
  })
})
