"""Write a Scene directory (same layout as the demo package) from raw arrays. Used by uploads and GAMUS tiles."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

DEFAULT_ORIGIN = (17.9700, 79.5800)


def write_scene(root: Path, *, sid: str, name: str, kind: str, rgb: Image.Image, rel_dem, rel_dsm, depth_pred, confidence, size_m: float, origin=DEFAULT_ORIGIN,
                crs: str = "EPSG:4326 (assumed)", buildings: list | None = None, landcover=None, truth_dem=None, truth_dsm=None, views: list | None = None,
                processing: dict | None = None, warnings: list | None = None, description: str = "", is_synthetic: bool = False, bounds_from_file: dict | None = None) -> dict:
    from ..core.geo import GeoTransform

    root = Path(root); (root / "_internal").mkdir(parents=True, exist_ok=True)
    img_px = rgb.size[0]; grid_n = int(rel_dem.shape[0])
    rgb.save(root / "satellite_scene.png")
    arrays = dict(rel_dem=rel_dem.astype(np.float32), rel_dsm=rel_dsm.astype(np.float32), depth_pred=depth_pred.astype(np.float32), confidence=confidence.astype(np.float32),
                  landcover=(landcover if landcover is not None else np.full((grid_n, grid_n), 255)).astype(np.uint8))
    if truth_dem is not None: arrays["truth_dem"] = truth_dem.astype(np.float32)
    if truth_dsm is not None: arrays["truth_dsm"] = truth_dsm.astype(np.float32)
    np.savez_compressed(root / "_internal" / "arrays.npz", **arrays)
    images = {"rgb": "satellite_scene.png"}; add_views = []
    for i, (direction, im) in enumerate(views or []):
        fn = f"view_{i+1}.png"; im.convert("RGB").save(root / fn); images[f"view_{i+1}"] = fn; add_views.append({"id": f"view_{i+1}", "filename": fn, "direction": direction})
    tf = GeoTransform(origin[0], origin[1], size_m)
    meta = {
        "id": sid, "name": name, "kind": kind, "is_synthetic": is_synthetic, "district": "Unknown", "region": name, "description": description or "Processed by the DepthWizard prototype pipeline.",
        "crs": crs, "origin": {"lat0": origin[0], "lon0": origin[1]}, "size_m": float(size_m), "img_px": img_px, "grid_n": grid_n, "cell_m": size_m / grid_n, "mpp": size_m / img_px,
        "bounds": tf.bounds, "center": tf.center, "acquisition": {"date": None, "sensor": "Unknown", "gsd_m": size_m / img_px}, "processing": processing or {},
        "regions": [{"id": "all", "name": "Full scene", "bbox": [0, 0, size_m, size_m], "description": "Entire processed area."}], "images": images, "additional_views": add_views,
        "warnings": warnings or [], "disclaimer": "Prototype output. Heights come from a heuristic/simulated estimator unless a trained model is plugged in.",
    }
    (root / "scene.json").write_text(json.dumps(meta, indent=1))
    (root / "buildings.json").write_text(json.dumps({"buildings": buildings or []}))
    for fn, obj in (("roads.geojson", {"type": "FeatureCollection", "features": []}), ("water.geojson", {"type": "FeatureCollection", "features": []}), ("trees.json", {"trees": []}),
                    ("timeseries.json", {"years": [], "changes": []}), ("gcp.json", {"gcps": []})):
        (root / fn).write_text(json.dumps(obj))
    return meta
