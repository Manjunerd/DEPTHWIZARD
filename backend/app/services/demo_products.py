"""Phase 2 of demo generation: derived rasters, GeoTIFFs, vector layers, seeded measurements, accuracy, metadata."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import accuracy, contours, measurements, render
from .buildings import buildings_geojson
from .dsm import write_geotiff
from .scene_store import Scene
from .terrain import stats


def write_all(out: Path):
    sc = Scene("_gen", out)
    files = {"depth": "depth_map.png", "elevation": "elevation_map.png", "confidence": "confidence_map.png", "slope": "slope_map.png", "hillshade": "hillshade.png", "dsm": "dsm_map.png"}
    for name, fn in files.items():
        render.render_layer(sc, name).save(out / fn)
    write_geotiff(out / "dsm.tif", sc.dsm, sc.tf, "Calibrated DSM (synthetic demo, metres)")
    write_geotiff(out / "dem.tif", sc.dem, sc.tf, "Calibrated DEM / bare earth (synthetic demo, metres)")
    (out / "contours.geojson").write_text(json.dumps(contours.contours_geojson(sc, 10)))
    (out / "buildings.geojson").write_text(json.dumps(buildings_geojson(sc)))
    # seeded measurements
    sc.measurements = []
    st = stats(sc); hp = st["highest_point"]
    tall = max(sc.buildings, key=lambda b: b["height"]); b14 = sc.building("B-014") or sc.buildings[0]
    cx, cy = b14["centroid"]
    measurements.add(sc, "distance", [tall["centroid"], [hp["x"], hp["y"]]], "Tallest building to summit", "demo")
    measurements.add(sc, "area", [[180, 560], [420, 560], [420, 700], [180, 700]], "Western cropland plot", "demo")
    measurements.add(sc, "height", [[cx + 30, cy], [cx, cy]], f"{b14['id']} height check", "demo")
    measurements.add(sc, "point", [[hp["x"], hp["y"]]], "Summit", "demo")
    (out / "measurements.geojson").write_text(json.dumps(measurements.to_geojson(sc)))
    (out / "accuracy.json").write_text(json.dumps(accuracy.compute(sc), indent=1))
    meta = json.loads((out / "scene.json").read_text())
    (out / "metadata.json").write_text(json.dumps({
        "synthetic": True, "name": meta["name"], "crs": meta["crs"], "bounds": meta["bounds"], "size_m": meta["size_m"], "gsd_m": meta["mpp"], "acquisition": meta["acquisition"], "processing": meta["processing"],
        "elevation_demo_values": {"valley_m": "120-150", "urban_m": "150-190", "hill_m": "190-350"}, "calibration": {k: sc.calibration[k] for k in ("status", "a", "b", "rmse", "n_gcp")}, "disclaimer": meta["disclaimer"]}, indent=1))
    # state file for the temp scene id must not linger
    sc.reset_state()
    (Path(out) / "measurements.geojson").exists()
