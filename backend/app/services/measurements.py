"""Coordinate-aware measurements (point, distance, area, height). Authoritative results come from here."""
from __future__ import annotations

import time

import numpy as np

from ..core import raster
from .scene_store import Scene
from .slope import point_info


def _pt(scene: Scene, x: float, y: float) -> dict:
    i = point_info(scene, x, y)
    return {k: i[k] for k in ("x", "y", "lat", "lon", "elevation", "surface_elevation", "slope_deg")}


def compute(scene: Scene, mtype: str, points: list[list[float]]) -> dict:
    pts = [(float(p[0]), float(p[1])) for p in points]
    if mtype == "point":
        if len(pts) < 1:
            raise ValueError("point measurement needs 1 point")
        return _pt(scene, *pts[0]) | {"px": pts[0][0] / scene.mpp, "py": (scene.size_m - pts[0][1]) / scene.mpp}
    if mtype == "distance":
        if len(pts) < 2:
            raise ValueError("distance measurement needs at least 2 points")
        segs, total, total3 = [], 0.0, 0.0
        for a, b in zip(pts[:-1], pts[1:]):
            d = float(np.hypot(b[0] - a[0], b[1] - a[1])); dz = float(scene.sample("dsm", *b) - scene.sample("dsm", *a))
            segs.append({"horizontal_m": d, "elevation_diff_m": dz}); total += d; total3 += float(np.hypot(d, dz))
        za, zb = float(scene.sample("dem", *pts[0])), float(scene.sample("dem", *pts[-1]))
        return {"distance_m": total, "distance_3d_m": total3, "elevation_diff_m": zb - za, "grade_pct": (zb - za) / total * 100 if total else 0.0,
                "start": _pt(scene, *pts[0]), "end": _pt(scene, *pts[-1]), "segments": segs}
    if mtype == "area":
        if len(pts) < 3:
            raise ValueError("area measurement needs at least 3 points")
        area = raster.polygon_area(pts); per = raster.polygon_perimeter(pts)
        mask = raster.poly_mask(pts, scene.grid_n, scene.size_m)
        if mask.any():
            sl = scene.slope[mask]; el = scene.dem[mask]; mean_sl = float(sl.mean()); mean_el = float(el.mean()); rng = [float(el.min()), float(el.max())]
        else:
            mean_sl, mean_el, rng = 0.0, float(scene.sample("dem", *pts[0])), [0.0, 0.0]
        return {"area_m2": area, "perimeter_m": per, "hectares": area / 1e4, "surface_area_m2": area / max(np.cos(np.radians(mean_sl)), 0.1), "mean_slope_deg": mean_sl, "mean_elevation": mean_el, "elevation_range": rng,
                "centroid": _pt(scene, float(np.mean([p[0] for p in pts])), float(np.mean([p[1] for p in pts])))}
    if mtype == "profile":
        if len(pts) < 2:
            raise ValueError("profile measurement needs at least 2 points")
        samples = 100
        return _profile(scene, pts, samples)
    if mtype == "height":
        if len(pts) < 2:
            raise ValueError("height measurement needs a ground point and a top point")
        g, t = pts[0], pts[1]
        ge = float(scene.sample("dem", *g)); te = float(scene.sample("dsm", *t)); h = te - ge
        res = {"height_m": h, "ground_elevation": ge, "top_elevation": te, "ground": _pt(scene, *g), "top": _pt(scene, *t), "horizontal_offset_m": float(np.hypot(t[0] - g[0], t[1] - g[1]))}
        if h < 0:
            res["warning"] = "Top point is lower than the ground point; check the order of the clicks."
        return res
    raise ValueError(f"unknown measurement type '{mtype}'")


def _profile(scene: Scene, pts: list[tuple[float, float]], samples: int) -> dict:
    """Elevation/surface/slope sampled at `samples` evenly-spaced stations along a polyline."""
    seg_len = [float(np.hypot(b[0] - a[0], b[1] - a[1])) for a, b in zip(pts[:-1], pts[1:])]
    total = sum(seg_len)
    if total <= 0:
        raise ValueError("profile points must not all coincide")
    stations = []
    cum = np.concatenate([[0.0], np.cumsum(seg_len)])
    targets = np.linspace(0, total, samples)
    for d in targets:
        i = int(np.searchsorted(cum, d, side="right") - 1); i = max(0, min(i, len(seg_len) - 1))
        t = (d - cum[i]) / seg_len[i] if seg_len[i] > 0 else 0.0
        x = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t; y = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t
        stations.append({"distance_m": float(d), "x": x, "y": y, "elevation": float(scene.sample("dem", x, y)), "surface_elevation": float(scene.sample("dsm", x, y)), "slope_deg": float(scene.sample("slope", x, y))})
    elevs = [s["elevation"] for s in stations]
    return {"length_m": total, "samples": len(stations), "stations": stations, "min_elevation": min(elevs), "max_elevation": max(elevs), "elevation_gain_m": sum(max(b - a, 0) for a, b in zip(elevs[:-1], elevs[1:])),
            "elevation_loss_m": sum(max(a - b, 0) for a, b in zip(elevs[:-1], elevs[1:])), "start": _pt(scene, *pts[0]), "end": _pt(scene, *pts[-1])}


def profile(scene: Scene, points: list[list[float]], samples: int = 100) -> dict:
    pts = [(float(p[0]), float(p[1])) for p in points]
    if len(pts) < 2:
        raise ValueError("profile needs at least 2 points")
    return _profile(scene, pts, samples)


def add(scene: Scene, mtype: str, points, label: str | None = None, source: str = "user") -> dict:
    res = compute(scene, mtype, points)
    with scene.lock:
        n = 1 + max([int(m["id"].split("-")[1]) for m in scene.measurements] + [0])
        m = {"id": f"M-{n:03d}", "type": mtype, "label": label or f"{mtype.title()} {n}", "points_xy": [[float(p[0]), float(p[1])] for p in points], "result": res, "created": time.strftime("%Y-%m-%dT%H:%M:%S"), "source": source}
        scene.measurements.append(m)
        scene.save_state()
    return m


def recompute_all(scene: Scene):
    """After recalibration measurement values must follow the new elevations."""
    for m in scene.measurements:
        try:
            m["result"] = compute(scene, m["type"], m["points_xy"])
        except Exception:
            pass


def to_geojson(scene: Scene) -> dict:
    feats = []
    for m in scene.measurements:
        ll = [list(scene.tf.ll(x, y)) for x, y in m["points_xy"]]
        if m["type"] == "area":
            geom = {"type": "Polygon", "coordinates": [ll + [ll[0]]]}
        elif len(ll) == 1:
            geom = {"type": "Point", "coordinates": ll[0]}
        else:
            geom = {"type": "LineString", "coordinates": ll}
        feats.append({"type": "Feature", "properties": dict(m), "geometry": geom})
    return {"type": "FeatureCollection", "name": "measurements", "features": feats}
