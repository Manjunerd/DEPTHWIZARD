"""Point queries, slope statistics and steep-area analysis."""
from __future__ import annotations

import numpy as np
from scipy import ndimage

from ..core import raster
from .scene_store import Scene

CLASSES = [(0, 5, "Flat / gentle"), (5, 15, "Moderate"), (15, 25, "Steep"), (25, 35, "Very steep"), (35, 90, "Extreme")]
LC_NAMES = {0: "bare ground / rock", 1: "cropland", 2: "forest", 3: "scrub / grass", 4: "built-up", 5: "water"}
COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def compass(deg: float) -> str:
    return COMPASS[int(((deg + 22.5) % 360) // 45)]


def point_in_poly(x: float, y: float, poly) -> bool:
    inside = False; n = len(poly); j = n - 1
    for i in range(n):
        xi, yi = poly[i]; xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def region_at(scene: Scene, x: float, y: float) -> str | None:
    hit = [r for r in scene.meta.get("regions", []) if r["bbox"][0] <= x <= r["bbox"][2] and r["bbox"][1] <= y <= r["bbox"][3]]
    return hit[0]["name"] if hit else None


def point_info(scene: Scene, x: float, y: float) -> dict:
    x = float(np.clip(x, 0, scene.size_m)); y = float(np.clip(y, 0, scene.size_m))
    sl = scene.sample("slope", x, y); asp = float(raster.sample_xy(scene.aspect, x, y, scene.size_m))
    lon, lat = scene.tf.ll(x, y)
    col = int(min(max(x / scene.cell, 0), scene.grid_n - 1)); row = int(min(max((scene.size_m - y) / scene.cell, 0), scene.grid_n - 1))
    bld = next((b["id"] for b in scene.buildings if point_in_poly(x, y, b["footprint"])), None)
    return {
        "x": x, "y": y, "lat": lat, "lon": lon, "px": x / scene.mpp, "py": (scene.size_m - y) / scene.mpp,
        "elevation": float(scene.sample("dem", x, y)), "surface_elevation": float(scene.sample("dsm", x, y)),
        "slope_deg": float(sl), "slope_pct": float(np.tan(np.radians(sl)) * 100), "aspect_deg": asp, "aspect": compass(asp),
        "confidence": float(scene.sample("confidence", x, y)), "landcover": LC_NAMES.get(int(scene.landcover[row, col]), "unknown"),
        "building_id": bld, "region": region_at(scene, x, y), "slope_class": next(c[2] for c in CLASSES if sl < c[1] or c[1] == 90),
    }


def slope_stats(scene: Scene, bbox=None) -> dict:
    s = scene.slope
    if bbox:
        x0, y0, x1, y1 = bbox
        c0, c1 = int(x0 / scene.cell), int(np.ceil(x1 / scene.cell)); r0, r1 = int((scene.size_m - y1) / scene.cell), int(np.ceil((scene.size_m - y0) / scene.cell))
        s = s[max(r0, 0):r1, max(c0, 0):c1]
    total = s.size
    classes = [{"min": lo, "max": hi, "label": name, "pct": float(((s >= lo) & (s < hi)).sum() / total * 100)} for lo, hi, name in CLASSES]
    return {"min": float(s.min()), "max": float(s.max()), "mean": float(s.mean()), "median": float(np.median(s)), "std": float(s.std()), "classes": classes,
            "steep_pct": float((s >= 25).sum() / total * 100), "unit": "deg"}


def steep_clusters(scene: Scene, threshold: float = 25.0, top: int = 3) -> list[dict]:
    m = ndimage.binary_opening(scene.slope >= threshold, iterations=1)
    lab, n = ndimage.label(m)
    out = []
    for i in range(1, n + 1):
        cells = np.argwhere(lab == i)
        if len(cells) < 25:
            continue
        r, c = cells.mean(0); x, y = (c + 0.5) * scene.cell, scene.size_m - (r + 0.5) * scene.cell
        lon, lat = scene.tf.ll(x, y)
        out.append({"x": float(x), "y": float(y), "lat": lat, "lon": lon, "area_m2": float(len(cells) * scene.cell ** 2), "max_slope": float(scene.slope[lab == i].max()), "region": region_at(scene, x, y)})
    return sorted(out, key=lambda d: -d["area_m2"])[:top]
