"""Shared fact extraction used by the chatbot and the captioner (everything is computed from the loaded scene)."""
from __future__ import annotations

import math

import numpy as np
from scipy import ndimage

from ..core import raster
from .scene_store import Scene
from .slope import LC_NAMES, compass, region_at
from .terrain import stats as scene_stats


def fmt_ll(lat: float, lon: float) -> str:
    return f"{abs(lat):.5f}°{'N' if lat >= 0 else 'S'}, {abs(lon):.5f}°{'E' if lon >= 0 else 'W'}"


def cell_to_xy(scene: Scene, r: float, c: float) -> tuple[float, float]:
    return (c + 0.5) * scene.cell, scene.size_m - (r + 0.5) * scene.cell


def landcover_shares(scene: Scene, mask: np.ndarray | None = None) -> list[tuple[str, float]]:
    lc = scene.landcover if mask is None else scene.landcover[mask]
    vals, cnt = np.unique(lc, return_counts=True)
    tot = cnt.sum()
    out = [(LC_NAMES.get(int(v), "unclassified"), float(c / tot * 100)) for v, c in zip(vals, cnt)]
    return sorted(out, key=lambda t: -t[1])


def mask_facts(scene: Scene, mask: np.ndarray) -> dict:
    dem, sl = scene.dem[mask], scene.slope[mask]
    return {"cells": int(mask.sum()), "area_km2": float(mask.sum() * scene.cell ** 2 / 1e6), "elev_min": float(dem.min()), "elev_mean": float(dem.mean()), "elev_max": float(dem.max()),
            "slope_mean": float(sl.mean()), "slope_max": float(sl.max()), "landcover": landcover_shares(scene, mask)}


def buildings_mask(scene: Scene) -> np.ndarray:
    m = np.zeros((scene.grid_n, scene.grid_n), bool)
    for b in scene.buildings:
        m |= raster.poly_mask(b["footprint"], scene.grid_n, scene.size_m)
    return m


def buffer_mask(scene: Scene, metres: float = 60.0) -> np.ndarray:
    bm = buildings_mask(scene)
    if not bm.any():
        return bm
    return ndimage.binary_dilation(bm, iterations=max(int(metres / scene.cell), 1)) & ~bm


def high_ground_clusters(scene: Scene, top: int = 3) -> list[dict]:
    dem = scene.dem; thr = float(dem.max() - 0.35 * (dem.max() - dem.min()))
    lab, n = ndimage.label(dem >= thr); out = []
    for i in range(1, n + 1):
        cells = np.argwhere(lab == i)
        if len(cells) < 40:
            continue
        r, c = cells.mean(0); x, y = cell_to_xy(scene, r, c); lon, lat = scene.tf.ll(x, y)
        out.append({"x": x, "y": y, "lat": lat, "lon": lon, "area_ha": float(len(cells) * scene.cell ** 2 / 1e4), "max_elev": float(dem[lab == i].max()), "region": region_at(scene, x, y)})
    return sorted(out, key=lambda d: -d["area_ha"])[:top] if out else []


def river_facts(scene: Scene) -> dict | None:
    water = scene.landcover == 5
    if not water.any():
        return None
    feats = scene.water.get("features", [])
    f = feats[0] if feats else None
    area = float(water.sum() * scene.cell ** 2)
    out = {"area_ha": area / 1e4, "name": (f or {}).get("properties", {}).get("name", "Water body"), "elev_surface": float(np.median(scene.dem[water]))}
    if f:
        pts = f["properties"]["points_xy"]; lv = f["properties"].get("level_m", [])
        inside = [(x, y) for x, y in pts if 0 <= x <= scene.size_m and 0 <= y <= scene.size_m]
        length = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(inside[:-1], inside[1:]))
        dx, dy = inside[-1][0] - inside[0][0], inside[-1][1] - inside[0][1]
        heading = (math.degrees(math.atan2(dx, dy)) + 360) % 360
        out.update({"length_m": length, "mean_width_m": area / length if length else None, "flow_direction": "from west to east" if 60 < heading < 120 else f"towards {compass(heading)}",
                    "drop_m": float(lv[0] - lv[-1]) if len(lv) > 1 else None, "bridges": sum(1 for r in scene.roads["features"] if r["properties"].get("bridge_spans"))})
    return out


def depth_facts(scene: Scene) -> dict:
    d, s = scene.depth_pred.ravel(), scene.dsm.ravel()
    corr = float(np.corrcoef(d, s)[0, 1])
    hi = np.unravel_index(np.argmax(scene.depth_pred), scene.depth_pred.shape); lo = np.unravel_index(np.argmin(scene.depth_pred), scene.depth_pred.shape)
    def loc(rc):
        x, y = cell_to_xy(scene, *rc); return {"x": x, "y": y, "region": region_at(scene, x, y)}
    lowconf = float((scene.confidence < 0.6).mean() * 100)
    return {"corr": corr, "brightest": loc(hi), "darkest": loc(lo), "low_conf_pct": lowconf, "range": (float(scene.depth_pred.min()), float(scene.depth_pred.max()))}
