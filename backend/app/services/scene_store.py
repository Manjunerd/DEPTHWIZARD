"""Scene model + project registry.

A *Scene* is everything the analysis endpoints need: imagery, relative (uncalibrated) depth/DSM
rasters, the current GCP calibration, buildings, roads, water, time-series metadata, measurements.
Demo scenes, uploaded images and GAMUS tiles all load into the same structure, so every service
(slope, contours, chatbot, export, ...) works on any of them.

Relative rasters (`rel_dem`, `rel_dsm`) are model outputs in arbitrary relative units. Metric
elevation is ``a * rel + b`` where (a, b) come from GCP calibration; that is why adding/removing
GCPs and re-calibrating genuinely changes elevation, slope, contours and building heights.
"""
from __future__ import annotations

import json
import shutil
import threading
import time
import uuid
from pathlib import Path

import numpy as np
from PIL import Image

from ..config import settings
from ..core import raster
from ..core.geo import GeoTransform

# Assumed (nominal) scale used while a scene has no usable GCPs: deliberately imperfect.
PRIOR_AB = (260.0, 95.0)
POOR_FIT_RMSE = 3.0


class SceneError(Exception):
    pass


class Scene:
    def __init__(self, sid: str, root: Path):
        self.id = sid
        self.root = Path(root)
        self.lock = threading.RLock()
        self.meta: dict = json.loads((self.root / "scene.json").read_text())
        self.tf = GeoTransform(self.meta["origin"]["lat0"], self.meta["origin"]["lon0"], self.meta["size_m"])
        self.size_m: float = float(self.meta["size_m"])
        self.img_px: int = int(self.meta["img_px"])
        self.grid_n: int = int(self.meta["grid_n"])
        self.cell: float = self.size_m / self.grid_n
        self.mpp: float = self.size_m / self.img_px

        arr = np.load(self.root / "_internal" / "arrays.npz")
        self.rel_dem = arr["rel_dem"].astype(np.float32)
        self.rel_dsm = arr["rel_dsm"].astype(np.float32)
        self.depth_pred = arr["depth_pred"].astype(np.float32)
        self.confidence = arr["confidence"].astype(np.float32)
        self.landcover = arr["landcover"].astype(np.uint8)
        self.truth_dem = arr["truth_dem"].astype(np.float32) if "truth_dem" in arr.files else None
        self.truth_dsm = arr["truth_dsm"].astype(np.float32) if "truth_dsm" in arr.files else None
        self.truth_buildings: list[dict] = json.loads((self.root / "_internal" / "truth_buildings.json").read_text()) if (self.root / "_internal" / "truth_buildings.json").exists() else []

        self.images: dict[str, str] = self.meta.get("images", {})
        self.buildings_raw: list[dict] = self._read_json("buildings.json", {"buildings": []})["buildings"]
        self.roads: dict = self._read_json("roads.geojson", {"type": "FeatureCollection", "features": []})
        self.water: dict = self._read_json("water.geojson", {"type": "FeatureCollection", "features": []})
        self.trees: list[dict] = self._read_json("trees.json", {"trees": []})["trees"]
        self.timeseries: dict = self._read_json("timeseries.json", {"years": [], "changes": []})
        self.gcps: list[dict] = self._read_json("gcp.json", {"gcps": []})["gcps"]
        self.measurements: list[dict] = self._load_measurements()
        self.warnings: list[str] = list(self.meta.get("warnings", []))
        self.version = 0
        self.calib: dict = {}
        self._applied_gcp_ids: list[str] = []
        self._cache: dict = {}
        self._load_state()
        self.calibrate()

    # ------------------------------------------------------------------ io
    def _read_json(self, name: str, default):
        p = self.root / name
        return json.loads(p.read_text()) if p.exists() else default

    def _load_measurements(self) -> list[dict]:
        fc = self._read_json("measurements.geojson", {"features": []})
        out = []
        for f in fc.get("features", []):
            p = dict(f.get("properties", {}))
            if "points_xy" in p:
                out.append(p)
        return out

    def _state_path(self) -> Path:
        d = settings.data_dir / "state"
        d.mkdir(parents=True, exist_ok=True)
        return d / f"{self.id}.json"

    def _load_state(self):
        p = self._state_path()
        if p.exists():
            try:
                st = json.loads(p.read_text())
                self.gcps = st.get("gcps", self.gcps)
                self.measurements = st.get("measurements", self.measurements)
                self._applied_gcp_ids = st.get("applied_gcp_ids", [])
            except Exception:  # corrupt state must never block startup
                pass

    def save_state(self):
        self._state_path().write_text(json.dumps({"gcps": self.gcps, "measurements": self.measurements, "applied_gcp_ids": self._applied_gcp_ids}))

    def reset_state(self):
        p = self._state_path()
        if p.exists():
            p.unlink()

    # -------------------------------------------------------- calibration
    def calibrate(self) -> dict:
        """Least-squares fit of elevation = a * rel_dem + b against the current GCPs."""
        with self.lock:
            pts = [g for g in self.gcps if g.get("enabled", True)]
            a, b = PRIOR_AB
            residuals: list[dict] = []
            mode, status = "prior", "uncalibrated"
            rmse = mae = mx = float("nan")
            if len(pts) >= 2:
                xs = np.array([g["x"] for g in pts]); ys = np.array([g["y"] for g in pts])
                el = np.array([g["elevation"] for g in pts], dtype=np.float64)
                rel = np.asarray(raster.sample_xy(self.rel_dem, xs, ys, self.size_m), dtype=np.float64)
                A = np.stack([rel, np.ones_like(rel)], axis=1)
                sol, *_ = np.linalg.lstsq(A, el, rcond=None)
                a, b = float(sol[0]), float(sol[1])
                pred = a * rel + b
                res = el - pred
                rmse = float(np.sqrt(np.mean(res ** 2))); mae = float(np.mean(np.abs(res))); mx = float(np.max(np.abs(res)))
                residuals = [{"id": g["id"], "label": g.get("label", g["id"]), "observed": float(o), "predicted": float(p), "residual": float(r)} for g, o, p, r in zip(pts, el, pred, res)]
                mode = "gcp"
                if a <= 1.0:
                    status = "poor_fit"
                elif rmse > POOR_FIT_RMSE:
                    status = "poor_fit"
                elif len(pts) < 3:
                    status = "calibrated_few_gcps"
                else:
                    status = "calibrated"
            note = {"uncalibrated": "Fewer than 2 usable GCPs: an assumed nominal scale is used, so absolute heights are uncertain.",
                    "calibrated_few_gcps": "Only 2 GCPs: the fit is exact but has no redundancy. Add 3+ well-spread GCPs.",
                    "calibrated": "Fit is consistent with the GCPs.",
                    "poor_fit": "Residuals are large or the fitted scale is implausible: check GCP elevations/positions and disable outliers."}[status]
            self.version += 1
            self._applied_gcp_ids = [g["id"] for g in pts]
            self._cache = {}
            self.calib = {
                "a": a, "b": b, "mode": mode, "status": status, "n_gcp": len(pts), "rmse": None if np.isnan(rmse) else rmse,
                "mae": None if np.isnan(mae) else mae, "max_abs": None if np.isnan(mx) else mx, "residuals": residuals,
                "version": self.version, "prior": {"a": PRIOR_AB[0], "b": PRIOR_AB[1]}, "note": note,
            }
            self._refresh_buildings()
            return self.calib

    @property
    def calibration(self) -> dict:
        cur = [g["id"] for g in self.gcps if g.get("enabled", True)]
        return {**self.calib, "pending": sorted(cur) != sorted(self._applied_gcp_ids), "n_gcp_total": len(self.gcps)}

    # ------------------------------------------------ calibrated rasters
    def _memo(self, key, fn):
        with self.lock:
            if key not in self._cache:
                self._cache[key] = fn()
            return self._cache[key]

    @property
    def dem(self) -> np.ndarray:
        return self._memo("dem", lambda: (self.calib["a"] * self.rel_dem + self.calib["b"]).astype(np.float32))

    @property
    def dsm(self) -> np.ndarray:
        return self._memo("dsm", lambda: (self.calib["a"] * self.rel_dsm + self.calib["b"]).astype(np.float32))

    @property
    def slope(self) -> np.ndarray:
        return self._memo("slope", lambda: raster.slope_deg(self.dem, self.cell).astype(np.float32))

    @property
    def aspect(self) -> np.ndarray:
        return self._memo("aspect", lambda: raster.aspect_deg(self.dem, self.cell).astype(np.float32))

    def sample(self, kind: str, x, y):
        arr = {"dem": self.dem, "dsm": self.dsm, "slope": self.slope, "confidence": self.confidence, "depth": self.depth_pred}[kind]
        return raster.sample_xy(arr, x, y, self.size_m)

    def in_bounds(self, x: float, y: float) -> bool:
        return 0 <= x <= self.size_m and 0 <= y <= self.size_m

    # ---------------------------------------------------------- buildings
    def _refresh_buildings(self):
        a, b = self.calib["a"], self.calib["b"]
        out = []
        for r in self.buildings_raw:
            fp = r["footprint"]
            g = a * r["rel_ground"] + b
            roof = a * r["rel_roof"] + b
            cx = float(np.mean([p[0] for p in fp])); cy = float(np.mean([p[1] for p in fp]))
            lon, lat = self.tf.ll(cx, cy)
            item = {k: v for k, v in r.items() if k not in ("rel_ground", "rel_roof")}
            item.update({
                "ground_elevation": round(float(g), 2), "roof_elevation": round(float(roof), 2), "height": round(float(roof - g), 2),
                "area": round(raster.polygon_area(fp), 1), "centroid": [round(cx, 2), round(cy, 2)], "lat": lat, "lon": lon,
                "footprint_lonlat": [list(self.tf.ll(px, py)) for px, py in fp],
            })
            out.append(item)
        self.buildings = out

    def building(self, bid: str) -> dict | None:
        bid = bid.upper()
        return next((b for b in self.buildings if b["id"] == bid), None)

    # ------------------------------------------------------------ assets
    def image_path(self, key: str) -> Path | None:
        name = self.images.get(key)
        return (self.root / name) if name and (self.root / name).exists() else None

    def rgb_image(self, key: str = "rgb") -> Image.Image:
        p = self.image_path(key)
        if not p:
            raise SceneError(f"image '{key}' not found")
        return Image.open(p).convert("RGB")


# ---------------------------------------------------------------- registry
class Registry:
    """In-memory registry of projects and their scenes (persisted as small json files)."""

    def __init__(self):
        self.lock = threading.RLock()
        self.projects: dict[str, dict] = {}
        self.scenes: dict[str, Scene] = {}
        self.index_path = settings.data_dir / "projects.json"
        self.projects_dir = settings.data_dir / "projects"
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self._load_index()
        self._ensure_demo()

    def _load_index(self):
        if self.index_path.exists():
            try:
                self.projects = json.loads(self.index_path.read_text())
            except Exception:
                self.projects = {}
        # a project that was still 'processing' when the server stopped cannot resume
        for p in self.projects.values():
            if p.get("status") == "processing":
                p["status"] = "error"; p["error"] = "Server restarted during processing"

    def save_index(self):
        with self.lock:
            self.index_path.write_text(json.dumps(self.projects, indent=1))

    def _ensure_demo(self):
        if not (settings.demo_dir / "scene.json").exists():
            from . import demo_generator  # generate on first start
            demo_generator.generate(settings.demo_dir)
        meta = json.loads((settings.demo_dir / "scene.json").read_text())
        self.projects.setdefault("demo", {
            "id": "demo", "name": meta["name"], "source": "demo", "status": "ready", "mode": "demo_replay",
            "created": time.time(), "files": [{"role": "primary", "filename": meta["images"]["rgb"], "direction": "Nadir", "width": meta["img_px"], "height": meta["img_px"], "format": "PNG (synthetic)", "crs": meta["crs"], "bounds": None}],
            "pipeline": None,
        })
        self.projects["demo"]["status"] = "ready"

    def scene_root(self, pid: str) -> Path:
        return settings.demo_dir if pid == "demo" else self.projects_dir / pid

    def get_scene(self, pid: str = "demo") -> Scene:
        with self.lock:
            if pid in self.scenes:
                return self.scenes[pid]
            proj = self.projects.get(pid)
            if not proj:
                raise KeyError(f"project '{pid}' not found")
            root = self.scene_root(pid)
            if not (root / "scene.json").exists():
                raise SceneError(f"project '{pid}' has no processed scene yet (status: {proj.get('status')})")
            self.scenes[pid] = Scene(pid, root)
            return self.scenes[pid]

    def new_project(self, name: str, source: str = "upload") -> dict:
        pid = uuid.uuid4().hex[:10]
        proj = {"id": pid, "name": name, "source": source, "status": "empty", "mode": None, "created": time.time(), "files": [], "pipeline": None}
        with self.lock:
            self.projects[pid] = proj
            (self.projects_dir / pid).mkdir(parents=True, exist_ok=True)
            self.save_index()
        return proj

    def drop_scene(self, pid: str):
        with self.lock:
            self.scenes.pop(pid, None)

    def reset_project(self, pid: str):
        with self.lock:
            sc = self.scenes.pop(pid, None)
            if sc:
                sc.reset_state()
            else:
                p = settings.data_dir / "state" / f"{pid}.json"
                if p.exists():
                    p.unlink()

    def delete_project(self, pid: str):
        if pid == "demo":
            raise SceneError("the built-in demo scene cannot be deleted")
        with self.lock:
            self.scenes.pop(pid, None)
            self.projects.pop(pid, None)
            shutil.rmtree(self.projects_dir / pid, ignore_errors=True)
            self.save_index()


registry: Registry | None = None


def get_registry() -> Registry:
    global registry
    if registry is None:
        registry = Registry()
    return registry
