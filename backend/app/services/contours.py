"""Contour extraction (contourpy) from the calibrated DEM."""
from __future__ import annotations

import numpy as np
import contourpy
from scipy import ndimage

from .scene_store import Scene

BASE_INTERVAL = 5


def _lines(scene: Scene) -> dict:
    """All 5 m contour levels as local-metre polylines (cached per calibration version)."""
    def make():
        dem = ndimage.gaussian_filter(scene.dem, 1.1)[::-1]  # flip so y ascends
        n = scene.grid_n
        xs = (np.arange(n) + 0.5) * scene.cell
        gen = contourpy.contour_generator(xs, xs, dem, line_type=contourpy.LineType.Separate)
        lo, hi = float(dem.min()), float(dem.max())
        levels = {}
        for lv in np.arange(np.ceil(lo / BASE_INTERVAL) * BASE_INTERVAL, hi, BASE_INTERVAL):
            segs = [np.asarray(s)[::2] for s in gen.lines(float(lv)) if len(s) >= 6]
            if segs:
                levels[float(lv)] = [np.round(s, 1) for s in segs]
        return levels
    return scene._memo("contour_levels", make)


def contours_xy(scene: Scene, interval: float = 10) -> dict:
    interval = max(BASE_INTERVAL, int(round(interval / BASE_INTERVAL)) * BASE_INTERVAL)
    out, labels = [], []
    for lv, segs in _lines(scene).items():
        if lv % interval:
            continue
        idx = (lv % (interval * 5)) == 0
        out.append({"elevation": lv, "index": bool(idx), "lines": [s.tolist() for s in segs]})
        if idx:
            for s in sorted(segs, key=len, reverse=True)[:2]:
                p = s[len(s) // 2]; labels.append({"x": float(p[0]), "y": float(p[1]), "elevation": lv})
    return {"interval": interval, "levels": out, "labels": labels[:45], "count": len(out), "min": float(scene.dem.min()), "max": float(scene.dem.max())}


def contours_geojson(scene: Scene, interval: float = 10) -> dict:
    data = contours_xy(scene, interval)
    feats = []
    for lvl in data["levels"]:
        coords = [[[round(float(a), 7), round(float(b), 7)] for a, b in (scene.tf.ll(x, y) for x, y in line)] for line in lvl["lines"]]
        feats.append({"type": "Feature", "properties": {"elevation": lvl["elevation"], "index": lvl["index"], "unit": "m"}, "geometry": {"type": "MultiLineString", "coordinates": coords}})
    return {"type": "FeatureCollection", "name": f"contours_{data['interval']}m", "properties": {"interval_m": data["interval"], "note": "Derived from the calibrated DEM"}, "features": feats}
