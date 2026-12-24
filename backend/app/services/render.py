"""Raster layer rendering (depth, elevation, DSM, slope, hillshade, confidence) -> PNG."""
from __future__ import annotations

import io

import numpy as np
from PIL import Image

from ..core import colormaps as cm
from ..core import raster
from .scene_store import Scene

LAYERS = ("depth", "elevation", "dsm", "slope", "hillshade", "confidence")
SLOPE_MAX = 45.0
CONF_MIN = 0.3


def _up(scene: Scene, a: np.ndarray) -> np.ndarray:
    return raster.resize_grid(a, scene.img_px, order=3)


def _hs(scene: Scene, arr: np.ndarray, zf=1.4) -> np.ndarray:
    return raster.hillshade(arr, scene.cell, az=315, alt=45, zfactor=zf)


def render_layer(scene: Scene, name: str) -> Image.Image:
    if name == "depth":
        rgb = cm.apply("magma", _up(scene, scene.depth_pred))
    elif name == "elevation":
        dem = scene.dem; lo, hi = float(dem.min()), float(dem.max())
        rgb = cm.apply("hypso", _up(scene, (dem - lo) / (hi - lo + 1e-9))) * (0.68 + 0.5 * _up(scene, _hs(scene, dem, 1.6)))[..., None]
    elif name == "dsm":
        dsm = scene.dsm; lo, hi = float(dsm.min()), float(dsm.max())
        rgb = cm.apply("dsm", _up(scene, (dsm - lo) / (hi - lo + 1e-9))) * (0.62 + 0.55 * _up(scene, _hs(scene, dsm, 1.2)))[..., None]
    elif name == "slope":
        rgb = cm.apply("slope", _up(scene, scene.slope / SLOPE_MAX)) * (0.86 + 0.28 * _up(scene, _hs(scene, scene.dem, 1.2)))[..., None]
    elif name == "hillshade":
        g = _up(scene, _hs(scene, scene.dsm, 1.5))
        rgb = np.repeat((40 + 200 * g)[..., None], 3, axis=2)
    elif name == "confidence":
        rgb = cm.apply("viridis", _up(scene, (scene.confidence - CONF_MIN) / (1 - CONF_MIN)))
    else:
        raise KeyError(name)
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))


def layer_png(scene: Scene, name: str) -> bytes:
    def make():
        buf = io.BytesIO(); render_layer(scene, name).save(buf, "PNG", optimize=False); return buf.getvalue()
    return scene._memo(("png", name), make)


def legends(scene: Scene) -> dict:
    dem, dsm = scene.dem, scene.dsm
    return {
        "depth": cm.legend("magma", 0, 1, "", "Relative depth (model output)", ["low", "", "high"]),
        "elevation": cm.legend("hypso", float(dem.min()), float(dem.max()), "m", "Elevation (calibrated DEM)"),
        "dsm": cm.legend("dsm", float(dsm.min()), float(dsm.max()), "m", "Surface elevation (DSM)"),
        "slope": cm.legend("slope", 0, SLOPE_MAX, "deg", "Terrain slope"),
        "hillshade": {"label": "Hillshade (315 deg / 45 deg)", "unit": "", "min": 0, "max": 1, "stops": [[0, "#282828"], [1, "#f0f0f0"]], "ticks": ["shadow", "", "lit"]},
        "confidence": cm.legend("viridis", CONF_MIN, 1.0, "", "Estimation confidence"),
        "height": cm.legend("dsm", 0, 36, "m", "Building height"),
    }
