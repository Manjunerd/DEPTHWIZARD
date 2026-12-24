"""Exports: images, GeoJSON, GeoTIFF, GLB/OBJ and the analysis report."""
from __future__ import annotations

import base64
import html
import io
import json
import time

from PIL import Image

from . import accuracy, contours, measurements, render, terrain
from .buildings import buildings_geojson
from .dsm import geotiff_bytes
from .scene_store import Scene

FORMATS = {
    "depth_png": ("Depth map (PNG)", "image/png"), "elevation_png": ("Elevation map (PNG)", "image/png"), "slope_png": ("Slope map (PNG)", "image/png"), "hillshade_png": ("Hillshade (PNG)", "image/png"),
    "confidence_png": ("Confidence map (PNG)", "image/png"), "dsm_png": ("DSM visualisation (PNG)", "image/png"),
    "geojson": ("All vector layers (GeoJSON)", "application/geo+json"), "buildings_geojson": ("Buildings (GeoJSON)", "application/geo+json"), "contours_geojson": ("Contours (GeoJSON)", "application/geo+json"),
    "measurements_geojson": ("Measurements (GeoJSON)", "application/geo+json"), "dsm_tif": ("DSM (GeoTIFF)", "image/tiff"), "dem_tif": ("DEM (GeoTIFF)", "image/tiff"),
    "glb": ("3D scene (GLB)", "model/gltf-binary"), "obj": ("3D terrain (OBJ)", "text/plain"), "report_html": ("Analysis report (HTML)", "text/html"), "report_md": ("Analysis report (Markdown)", "text/markdown"),
}


def all_geojson(scene: Scene, interval: int = 10) -> dict:
    feats = []
    for layer, fc in (("buildings", buildings_geojson(scene)), ("roads", scene.roads), ("contours", contours.contours_geojson(scene, interval)), ("measurements", measurements.to_geojson(scene))):
        for f in fc["features"]:
            f = json.loads(json.dumps(f)); f["properties"]["layer"] = layer
            f["properties"].pop("points_xy", None); feats.append(f)
    for g in scene.gcps:
        feats.append({"type": "Feature", "properties": {**{k: v for k, v in g.items()}, "layer": "gcp"}, "geometry": {"type": "Point", "coordinates": [g["lon"], g["lat"], g["elevation"]]}})
    return {"type": "FeatureCollection", "name": f"depthwizard_{scene.id}", "properties": {"synthetic": bool(scene.meta.get("is_synthetic")), "crs": "EPSG:4326"}, "features": feats}


def export(scene: Scene, fmt: str, interval: int = 10) -> tuple[bytes, str, str]:
    if fmt not in FORMATS:
        raise KeyError(fmt)
    base = f"depthwizard_{scene.id}"; mt = FORMATS[fmt][1]
    if fmt.endswith("_png"):
        name = fmt[:-4]; return render.layer_png(scene, name), f"{base}_{name}.png", mt
    if fmt == "geojson": return json.dumps(all_geojson(scene, interval)).encode(), f"{base}_layers.geojson", mt
    if fmt == "buildings_geojson": return json.dumps(buildings_geojson(scene)).encode(), f"{base}_buildings.geojson", mt
    if fmt == "contours_geojson": return json.dumps(contours.contours_geojson(scene, interval)).encode(), f"{base}_contours_{interval}m.geojson", mt
    if fmt == "measurements_geojson": return json.dumps(measurements.to_geojson(scene)).encode(), f"{base}_measurements.geojson", mt
    if fmt == "dsm_tif": return geotiff_bytes(scene.dsm, scene.tf, "Calibrated DSM (m)"), f"{base}_dsm.tif", mt
    if fmt == "dem_tif": return geotiff_bytes(scene.dem, scene.tf, "Calibrated DEM (m)"), f"{base}_dem.tif", mt
    if fmt == "glb": return terrain.build_glb(scene), f"{base}.glb", mt
    if fmt == "obj": return terrain.build_obj(scene).encode(), f"{base}.obj", mt
    if fmt == "report_md": return report_md(scene).encode(), f"{base}_report.md", mt
    return report_html(scene).encode(), f"{base}_report.html", mt


# ------------------------------------------------------------------ report
def _facts(scene: Scene) -> dict:
    st = terrain.stats(scene); acc = accuracy.compute(scene); cal = scene.calibration
    warnings = list(scene.warnings)
    if cal["status"] in ("uncalibrated", "poor_fit", "calibrated_few_gcps"): warnings.append(f"Calibration status is '{cal['status'].replace('_', ' ')}': absolute elevations and heights are uncertain.")
    if cal.get("pending"): warnings.append("GCP changes are pending; press Recalibrate to apply them.")
    if scene.meta.get("is_synthetic"): warnings.append("All values are synthetic demonstration data. The accuracy section is a demo evaluation, not real model performance.")
    warnings.append("Vertical exaggeration in the 3D viewer is a visualisation setting only and does not change any measured value.")
    return {"st": st, "acc": acc, "cal": cal, "warn": warnings}


def report_md(scene: Scene) -> str:
    f = _facts(scene); st, cal = f["st"], f["cal"]; m = scene.meta
    L = [f"# DepthWizard analysis report - {m['name']}", f"_Generated {time.strftime('%Y-%m-%d %H:%M')}_", "", "## Scene",
         f"- CRS: {m['crs']}", f"- Bounds: W {m['bounds']['west']:.5f}, S {m['bounds']['south']:.5f}, E {m['bounds']['east']:.5f}, N {m['bounds']['north']:.5f}", f"- Extent: {m['size_m']:.0f} m square; image {m['img_px']} px", "",
         "## Processing", f"- Mode: {m.get('processing', {}).get('mode')}", f"- Estimator: {m.get('processing', {}).get('estimator')}", "", "## Elevation statistics (DEM)",
         f"- min {st['dem']['min']:.1f} m / mean {st['dem']['mean']:.1f} m / max {st['dem']['max']:.1f} m", "", "## Slope statistics",
         f"- min {st['slope']['min']:.1f} deg / mean {st['slope']['mean']:.1f} deg / max {st['slope']['max']:.1f} deg; steeper than 25 deg: {st['slope']['steep_pct']:.1f}%", "", f"## Buildings ({len(scene.buildings)})",
         "| ID | Height m | Ground m | Roof m | Area m2 | Conf |", "|---|---|---|---|---|---|"]
    L += [f"| {b['id']} | {b['height']:.1f} | {b['ground_elevation']:.1f} | {b['roof_elevation']:.1f} | {b['area']:.0f} | {b['confidence']*100:.0f}% |" for b in scene.buildings]
    L += ["", f"## Measurements ({len(scene.measurements)})"] + [f"- {x['id']} {x['label']} ({x['type']}): " + ", ".join(f"{k}={v:.2f}" for k, v in x["result"].items() if isinstance(v, (int, float))) for x in scene.measurements]
    L += ["", "## Accuracy", (f"Demo / synthetic evaluation: MAE {f['acc']['summary']['mae_m']:.2f} m, RMSE {f['acc']['summary']['rmse_m']:.2f} m" if f["acc"]["available"] else f['acc']["message"]), "", f"## GCPs ({len(scene.gcps)})",
          f"Status: {cal['status']} (RMSE {cal['rmse'] if cal['rmse'] is None else round(cal['rmse'], 2)} m)"] + [f"- {g['id']}: lat {g['lat']:.6f}, lon {g['lon']:.6f}, {g['elevation']:.1f} m" for g in scene.gcps]
    L += ["", "## Warnings"] + [f"- {w}" for w in f["warn"]]
    return "\n".join(L)


def _b64(img: Image.Image, w=520) -> str:
    im = img.convert("RGB"); im.thumbnail((w, w)); buf = io.BytesIO(); im.save(buf, "JPEG", quality=80); return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _tbl(head, rows):
    return "<table><thead><tr>" + "".join(f"<th>{html.escape(str(h))}</th>" for h in head) + "</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in r) + "</tr>" for r in rows) + "</tbody></table>"


def report_html(scene: Scene) -> str:
    f = _facts(scene); st, cal, acc = f["st"], f["cal"], f["acc"]; m = scene.meta
    rgb = _b64(scene.rgb_image("rgb")); el = _b64(render.render_layer(scene, "elevation"))
    fields = [("Scene", m["name"]), ("CRS", m["crs"]), ("Extent", f"{m['size_m']:.0f} m x {m['size_m']:.0f} m"), ("Image", f"{m['img_px']} px ({m['mpp']:.2f} m/px)"),
              ("Bounds", f"W {m['bounds']['west']:.5f} S {m['bounds']['south']:.5f} E {m['bounds']['east']:.5f} N {m['bounds']['north']:.5f}"), ("Processing mode", m.get("processing", {}).get("mode")), ("Estimator", m.get("processing", {}).get("estimator"))]
    css = "body{font:14px/1.5 'Barlow','Segoe UI',sans-serif;background:#1e2024;color:#d9dde2;margin:0;padding:32px}main{max-width:980px;margin:auto}h1{font-size:26px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 8px;border-bottom:1px solid #3a3f47;padding-bottom:4px}table{border-collapse:collapse;width:100%;margin:8px 0}th,td{border:1px solid #3a3f47;padding:4px 8px;text-align:left;font-variant-numeric:tabular-nums}th{background:#2b2f35}.warn{background:#3a3021;border:1px solid #7a6431;padding:8px 12px;margin:4px 0;border-radius:4px}.imgs{display:flex;gap:12px}.imgs img{width:49%;border:1px solid #3a3f47}.muted{color:#8c939d}@media print{body{background:#fff;color:#000}th{background:#eee}.warn{background:#fff3cd;color:#000}}"
    p = [f"<!doctype html><html><head><meta charset='utf-8'><title>DepthWizard report - {html.escape(m['name'])}</title><style>{css}</style></head><body><main>",
         f"<h1>DepthWizard analysis report</h1><div class='muted'>{html.escape(m['name'])} - generated {time.strftime('%Y-%m-%d %H:%M')}</div>",
         "<h2>Scene and input</h2>" + _tbl(["Field", "Value"], fields), f"<div class='imgs'><img src='{rgb}' alt='RGB'><img src='{el}' alt='Elevation'></div>",
         "<h2>Elevation statistics</h2>" + _tbl(["", "Min (m)", "Mean (m)", "Max (m)", "Std (m)"], [[k.upper(), *(f"{st[k][q]:.1f}" for q in ("min", "mean", "max", "std"))] for k in ("dem", "dsm")]),
         "<h2>Slope statistics</h2>" + _tbl(["Class", "Range", "Area %"], [[c["label"], f"{c['min']}-{c['max'] if c['max'] < 90 else '90'} deg", f"{c['pct']:.1f}"] for c in st["slope"]["classes"]]) + f"<p>Mean {st['slope']['mean']:.1f} deg, max {st['slope']['max']:.1f} deg.</p>",
         f"<h2>Buildings ({len(scene.buildings)})</h2>" + _tbl(["ID", "Type", "Height (m)", "Ground (m)", "Roof (m)", "Footprint (m2)", "Confidence"], [[b["id"], b["type"], f"{b['height']:.1f}", f"{b['ground_elevation']:.1f}", f"{b['roof_elevation']:.1f}", f"{b['area']:.0f}", f"{b['confidence']*100:.0f}%"] for b in scene.buildings]),
         f"<h2>Measurements ({len(scene.measurements)})</h2>" + _tbl(["ID", "Type", "Label", "Result"], [[x["id"], x["type"], x["label"], "; ".join(f"{k}: {v:.2f}" for k, v in x["result"].items() if isinstance(v, (int, float)) and k in ("distance_m", "distance_3d_m", "area_m2", "perimeter_m", "height_m", "elevation")) ] for x in scene.measurements])]
    if acc["available"]:
        s = acc["summary"]; p.append("<h2>Accuracy (demo / synthetic evaluation)</h2>" + _tbl(["Metric", "Value"], [["DSM MAE", f"{s['mae_m']:.2f} m"], ["DSM RMSE", f"{s['rmse_m']:.2f} m"], ["Building height MAE", f"{s['building_height_mae_m']:.2f} m"], ["Footprint IoU", f"{s['footprint_iou']:.2f}"], ["Mean confidence", f"{s['confidence_mean']*100:.0f}%"], ["Registration error", f"{s['registration_error_m']:.2f} m"]]) + f"<p class='muted'>{html.escape(acc['disclaimer'])}</p>")
    else:
        p.append(f"<h2>Accuracy</h2><p>{html.escape(acc['message'])}</p>")
    rm = "n/a" if cal["rmse"] is None else f"{cal['rmse']:.2f} m"
    p.append(f"<h2>GCPs and calibration</h2><p>Status: <b>{cal['status'].replace('_', ' ')}</b>, residual RMSE {rm}, scale {cal['a']:.1f}, offset {cal['b']:.1f}.</p>" + _tbl(["ID", "Lat", "Lon", "Elevation (m)", "Enabled"], [[g["id"], f"{g['lat']:.6f}", f"{g['lon']:.6f}", f"{g['elevation']:.1f}", g.get("enabled", True)] for g in scene.gcps]))
    p.append("<h2>Warnings</h2>" + "".join(f"<div class='warn'>{html.escape(w)}</div>" for w in f["warn"]) + "</main></body></html>")
    return "".join(p)
