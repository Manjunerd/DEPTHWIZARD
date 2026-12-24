"""DSM/DEM products and GeoTIFF output."""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np

from ..core.geo import GeoTransform
from .scene_store import Scene


def write_geotiff(path: str | Path, arr: np.ndarray, tf: GeoTransform, description: str = ""):
    import rasterio

    n = arr.shape[0]
    with rasterio.open(path, "w", driver="GTiff", height=n, width=arr.shape[1], count=1, dtype="float32", crs="EPSG:4326", transform=tf.affine(n), compress="deflate", nodata=-9999.0) as dst:
        dst.write(arr.astype("float32"), 1)
        dst.update_tags(DESCRIPTION=description or "DepthWizard synthetic demo product", SYNTHETIC="true", UNITS="metre")


def geotiff_bytes(arr: np.ndarray, tf: GeoTransform, description: str = "") -> bytes:
    import rasterio
    from rasterio.io import MemoryFile

    n = arr.shape[0]
    with MemoryFile() as mem:
        with mem.open(driver="GTiff", height=n, width=arr.shape[1], count=1, dtype="float32", crs="EPSG:4326", transform=tf.affine(n), compress="deflate", nodata=-9999.0) as dst:
            dst.write(arr.astype("float32"), 1)
            dst.update_tags(DESCRIPTION=description)
        return mem.read()


def dsm_summary(scene: Scene) -> dict:
    a = scene.calibration
    return {
        "project_id": scene.id, "version": scene.version, "grid": {"width": scene.grid_n, "height": scene.grid_n, "cell_m": scene.cell, "dtype": "float32"},
        "calibration_status": a["status"], "scale": a["a"], "offset": a["b"], "rmse": a["rmse"],
        "dsm": {"min": float(scene.dsm.min()), "max": float(scene.dsm.max()), "mean": float(scene.dsm.mean())},
        "dem": {"min": float(scene.dem.min()), "max": float(scene.dem.max()), "mean": float(scene.dem.mean())},
        "grid_url": f"/api/grid/{scene.id}/dsm?v={scene.version}", "dem_grid_url": f"/api/grid/{scene.id}/dem?v={scene.version}",
        "geotiff_url": f"/api/export?project_id={scene.id}&format=dsm_tif",
    }
