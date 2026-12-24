"""GCP management + calibration (scale/offset fit lives in Scene.calibrate)."""
from __future__ import annotations

from . import measurements
from .scene_store import Scene


def list_gcps(scene: Scene) -> dict:
    return {"project_id": scene.id, "gcps": scene.gcps, "calibration": scene.calibration, "synthetic": bool(scene.meta.get("is_synthetic"))}


def add_gcp(scene: Scene, elevation: float, lat: float | None = None, lon: float | None = None, x: float | None = None, y: float | None = None,
            px: float | None = None, py: float | None = None, label: str | None = None) -> dict:
    if lat is not None and lon is not None:
        x, y = scene.tf.xy(lon, lat)
    elif px is not None and py is not None:
        x, y = px * scene.mpp, scene.size_m - py * scene.mpp
    if x is None or y is None:
        raise ValueError("Provide lat/lon, image pixel (px, py) or local x/y")
    if not scene.in_bounds(x, y):
        raise ValueError("Point is outside the scene bounds")
    lon, lat = scene.tf.ll(x, y)
    with scene.lock:
        n = 1 + max([int(g["id"].split("-")[1]) for g in scene.gcps if g["id"].startswith("GCP-")] + [0])
        g = {"id": f"GCP-{n:02d}", "label": label or f"GCP-{n:02d}", "x": float(x), "y": float(y), "px": float(x / scene.mpp), "py": float((scene.size_m - y) / scene.mpp), "lat": lat, "lon": lon,
             "elevation": float(elevation), "accuracy_m": None, "source": "user", "enabled": True,
             "model_elevation": float(scene.sample("dem", x, y))}
        scene.gcps.append(g); scene.save_state()
    return g


def remove_gcp(scene: Scene, gid: str) -> bool:
    with scene.lock:
        n = len(scene.gcps); scene.gcps[:] = [g for g in scene.gcps if g["id"] != gid]; scene.save_state()
        return len(scene.gcps) < n


def toggle_gcp(scene: Scene, gid: str, enabled: bool) -> bool:
    with scene.lock:
        for g in scene.gcps:
            if g["id"] == gid:
                g["enabled"] = enabled; scene.save_state(); return True
    return False


def calibrate(scene: Scene) -> dict:
    cal = scene.calibrate()
    measurements.recompute_all(scene)
    scene.save_state()
    return {"project_id": scene.id, "calibration": scene.calibration, "version": scene.version}
