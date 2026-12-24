"""Scene statistics, raw grids and 3D mesh export (GLB / OBJ)."""
from __future__ import annotations

import io

import numpy as np

from ..core import raster
from . import slope as slope_svc
from .buildings import list_buildings
from .scene_store import Scene


def _s(a):
    return {"min": float(a.min()), "max": float(a.max()), "mean": float(a.mean()), "median": float(np.median(a)), "std": float(a.std())}


def stats(scene: Scene) -> dict:
    def make():
        dem, dsm = scene.dem, scene.dsm
        hist, edges = np.histogram(dem, bins=24)
        srt = np.sort(dem.ravel())[::-1]; idx = np.linspace(0, len(srt) - 1, 60).astype(int)
        hyps = [{"area_pct": float(i / (len(srt) - 1) * 100), "elevation": float(srt[i])} for i in idx]
        b = list_buildings(scene)["summary"]
        conf_hist, ce = np.histogram(scene.confidence, bins=14, range=(0.3, 1.0))
        r_hi = np.unravel_index(np.argmax(dem), dem.shape); r_lo = np.unravel_index(np.argmin(dem), dem.shape)
        def pt(rc):
            x, y = (rc[1] + .5) * scene.cell, scene.size_m - (rc[0] + .5) * scene.cell; lon, lat = scene.tf.ll(x, y)
            return {"x": float(x), "y": float(y), "lat": lat, "lon": lon, "elevation": float(dem[rc])}
        regions = []
        for r in scene.meta.get("regions", []):
            x0, y0, x1, y1 = r["bbox"]; c0, c1 = int(x0 / scene.cell), int(x1 / scene.cell); r0, r1 = int((scene.size_m - y1) / scene.cell), int((scene.size_m - y0) / scene.cell)
            sub = dem[r0:r1, c0:c1]
            regions.append({**r, "area_km2": (x1 - x0) * (y1 - y0) / 1e6, "elev_min": float(sub.min()), "elev_mean": float(sub.mean()), "elev_max": float(sub.max()), "mean_slope": float(scene.slope[r0:r1, c0:c1].mean())})
        return {
            "dem": _s(dem), "dsm": _s(dsm), "histogram": [{"lo": float(edges[i]), "hi": float(edges[i + 1]), "count": int(hist[i])} for i in range(len(hist))], "hypsometric": hyps,
            "slope": slope_svc.slope_stats(scene), "buildings": {"count": len(scene.buildings), **b, "avg_confidence": float(np.mean([x["confidence"] for x in scene.buildings])) if scene.buildings else None},
            "confidence": {"mean": float(scene.confidence.mean()), "min": float(scene.confidence.min()), "histogram": [{"lo": float(ce[i]), "hi": float(ce[i + 1]), "count": int(conf_hist[i])} for i in range(len(conf_hist))]},
            "highest_point": pt(r_hi), "lowest_point": pt(r_lo), "regions": regions, "area_km2": (scene.size_m / 1000) ** 2,
        }
    return scene._memo("stats", make)


def grid_bytes(scene: Scene, kind: str) -> bytes:
    arr = {"dem": scene.dem, "dsm": scene.dsm}[kind]
    return np.ascontiguousarray(arr, dtype="<f4").tobytes()


# ------------------------------------------------------------------ meshes
def _terrain_mesh(scene: Scene, res: int):
    dem = scene.dem; stride = max(scene.grid_n // res, 1); sub = dem[::stride, ::stride]; n = sub.shape[0]
    xs = (np.arange(n) * stride + 0.5) * scene.cell; ys = scene.size_m - (np.arange(n) * stride + 0.5) * scene.cell
    X, Y = np.meshgrid(xs, ys); ref = float(dem.min())
    V = np.stack([X - scene.size_m / 2, sub - ref, -(Y - scene.size_m / 2)], -1).reshape(-1, 3)
    idx = np.arange(n * n).reshape(n, n); a, b, c, d = idx[:-1, :-1].ravel(), idx[:-1, 1:].ravel(), idx[1:, :-1].ravel(), idx[1:, 1:].ravel()
    F = np.concatenate([np.stack([a, c, b], 1), np.stack([b, c, d], 1)])
    UV = np.stack([X / scene.size_m, Y / scene.size_m], -1).reshape(-1, 2)  # v=1 at north
    return V, F, UV, ref, X, Y


def _building_boxes(scene: Scene, ref: float):
    verts, faces, cols = [], [], []
    palette = {"residential": (196, 150, 120), "commercial": (200, 200, 196), "industrial": (150, 158, 164), "institutional": (206, 184, 150)}
    for b in scene.buildings:
        fp = b["footprint"]; base = min(scene.sample("dem", x, y) for x, y in fp) - 1.0; top = b["roof_elevation"]
        k = len(verts)
        for x, y in fp: verts.append([x - scene.size_m / 2, base - ref, -(y - scene.size_m / 2)])
        for x, y in fp: verts.append([x - scene.size_m / 2, top - ref, -(y - scene.size_m / 2)])
        for i in range(4):
            j = (i + 1) % 4; faces += [[k + i, k + j, k + 4 + j], [k + i, k + 4 + j, k + 4 + i]]
        faces += [[k + 4, k + 5, k + 6], [k + 4, k + 6, k + 7], [k, k + 2, k + 1], [k, k + 3, k + 2]]
        cols += [palette.get(b["type"], (190, 190, 190))] * 8
    return np.array(verts, float).reshape(-1, 3), np.array(faces, int).reshape(-1, 3), np.array(cols, np.uint8).reshape(-1, 3)


def build_glb(scene: Scene, res: int = 256) -> bytes:
    import trimesh
    from PIL import Image

    V, F, UV, ref, *_ = _terrain_mesh(scene, res)
    tex = scene.rgb_image("rgb")
    mat = trimesh.visual.material.PBRMaterial(baseColorTexture=tex, metallicFactor=0.0, roughnessFactor=1.0)
    terrain = trimesh.Trimesh(V, F, visual=trimesh.visual.TextureVisuals(uv=UV, material=mat), process=False)
    sc = trimesh.Scene(); sc.add_geometry(terrain, geom_name="terrain")
    bv, bf, bc = _building_boxes(scene, ref)
    if len(bf):
        sc.add_geometry(trimesh.Trimesh(bv, bf, vertex_colors=bc, process=False), geom_name="buildings")
    sc.metadata = {"generator": "DepthWizard prototype", "synthetic": bool(scene.meta.get("is_synthetic")), "note": "Vertical scale 1:1. Origin at scene centre; Y up; units metres."}
    return sc.export(file_type="glb")


def build_obj(scene: Scene, res: int = 192) -> str:
    V, F, _, ref, X, Y = _terrain_mesh(scene, res)
    rgb = np.asarray(scene.rgb_image("rgb"))
    px = np.clip((X.ravel() / scene.mpp).astype(int), 0, scene.img_px - 1); py = np.clip(((scene.size_m - Y.ravel()) / scene.mpp).astype(int), 0, scene.img_px - 1)
    C = rgb[py, px] / 255.0
    out = io.StringIO(); out.write("# DepthWizard prototype export (vertex colours: x y z r g b). Units: metres, Y up.\no terrain\n")
    for v, c in zip(V, C): out.write(f"v {v[0]:.2f} {v[1]:.2f} {v[2]:.2f} {c[0]:.3f} {c[1]:.3f} {c[2]:.3f}\n")
    for f in F + 1: out.write(f"f {f[0]} {f[1]} {f[2]}\n")
    bv, bf, bc = _building_boxes(scene, ref); off = len(V); out.write("o buildings\n")
    for v, c in zip(bv, bc): out.write(f"v {v[0]:.2f} {v[1]:.2f} {v[2]:.2f} {c[0]/255:.3f} {c[1]/255:.3f} {c[2]/255:.3f}\n")
    for f in bf + 1 + off: out.write(f"f {f[0]} {f[1]} {f[2]}\n")
    return out.getvalue()
