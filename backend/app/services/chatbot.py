"""Deterministic, local scene assistant. Every answer is computed from the loaded scene arrays.

Swap-in point for a real LLM: keep `answer()`'s signature and feed the same facts as tool results / context.
"""
from __future__ import annotations

import re

import numpy as np

from . import analysis_facts as F
from .scene_store import Scene
from .slope import point_info, slope_stats, steep_clusters
from .terrain import stats as scene_stats

SUGGESTIONS = ["What is the highest point?", "Which building is tallest?", "What is the average elevation?", "Which areas are steep?", "What does the depth map show?", "How accurate is the calibration?"]


def _resp(text, intent, data=None, locate=None, follow=None):
    return {"answer": text, "intent": intent, "data": data or {}, "locate": locate, "suggestions": follow or SUGGESTIONS[:4], "generated_by": "local rule-based assistant (demo)"}


def _bld_text(b: dict, detail: bool = True) -> str:
    s = f"{b['id']}, a {b['name'].lower()}, stands about {b['height']:.1f} m tall (ground at {b['ground_elevation']:.1f} m, roof at {b['roof_elevation']:.1f} m)."
    if detail:
        s += f" Its footprint is roughly {b['area']:.0f} m² and detection confidence is {b['confidence']*100:.0f}%."
    return s


def answer(scene: Scene, message: str, context: dict | None = None) -> dict:
    q = message.strip(); ql = q.lower(); ctx = context or {}
    st = scene_stats(scene); pt = ctx.get("point"); sel = ctx.get("building_id")
    here = bool(re.search(r"\b(here|this point|this spot|selected|clicked|this location)\b", ql))

    m = re.search(r"\bb[- ]?0*(\d{1,3})\b", ql)
    if m:
        b = scene.building(f"B-{int(m.group(1)):03d}")
        if not b:
            return _resp(f"I can't find a building B-{int(m.group(1)):03d}. This scene has {len(scene.buildings)} buildings (B-001 to B-{len(scene.buildings):03d}).", "building_missing")
        return _resp(_bld_text(b), "building", b, {"building_id": b["id"]})
    if here and sel and re.search(r"height|tall|building|roof", ql):
        b = scene.building(sel)
        if b:
            return _resp(_bld_text(b), "building", b, {"building_id": b["id"]})
    if re.search(r"tallest|highest building|biggest building", ql) and scene.buildings:
        b = max(scene.buildings, key=lambda x: x["height"]); nxt = sorted(scene.buildings, key=lambda x: -x["height"])[1]
        return _resp(f"The tallest building is {b['id']}, a {b['name'].lower()}, at about {b['height']:.1f} m (ground {b['ground_elevation']:.1f} m, roof {b['roof_elevation']:.1f} m). The next tallest is {nxt['id']} at {nxt['height']:.1f} m.", "tallest_building", b, {"building_id": b["id"]})
    if re.search(r"shortest|lowest building|smallest building", ql) and scene.buildings:
        b = min(scene.buildings, key=lambda x: x["height"])
        return _resp(f"The shortest building is {_bld_text(b, False)}", "shortest_building", b, {"building_id": b["id"]})
    if re.search(r"how many building|number of building|building count|list.*buildings|buildings? (in|detected)", ql) or ql.strip() in ("buildings", "describe the buildings"):
        bs = st["buildings"]
        if not scene.buildings:
            return _resp("No buildings are detected in this project (building detection needs a trained model or a GAMUS-style reference).", "buildings")
        return _resp(f"{bs['count']} buildings are detected, averaging {bs['mean_height']:.1f} m in height (range {bs['min_height']:.1f}-{bs['max_height']:.1f} m) with a combined footprint of {bs['total_footprint_m2']:.0f} m². The tallest is {bs['tallest']}.", "buildings", bs)
    if re.search(r"highest|peak|summit|top of|maximum elevation|highest point", ql):
        h = st["highest_point"]; cl = F.high_ground_clusters(scene, 1)
        extra = f" It lies in {cl[0]['region']}." if cl and cl[0]["region"] else ""
        return _resp(f"The highest terrain point is {h['elevation']:.1f} m at {F.fmt_ll(h['lat'], h['lon'])} (bare-earth DEM).{extra} Surface height including canopy peaks at {st['dsm']['max']:.1f} m.", "highest_point", h, {"x": h["x"], "y": h["y"]})
    if re.search(r"lowest|minimum elevation|lowest point|valley floor", ql):
        l = st["lowest_point"]
        return _resp(f"The lowest point is {l['elevation']:.1f} m at {F.fmt_ll(l['lat'], l['lon'])}.", "lowest_point", l, {"x": l["x"], "y": l["y"]})
    if re.search(r"average|mean|avg", ql) and re.search(r"elevation|height|altitude", ql):
        d = st["dem"]
        return _resp(f"The average terrain elevation is {d['mean']:.1f} m (median {d['median']:.1f} m), ranging from {d['min']:.1f} m to {d['max']:.1f} m. Regional means: " + "; ".join(f"{r['name']} {r['elev_mean']:.0f} m" for r in st["regions"]) + ".", "avg_elevation", d)
    if re.search(r"steep|steepest|unstable|landslide", ql):
        cl = steep_clusters(scene, 25, 3); sp = st["slope"]["steep_pct"]
        if not cl:
            return _resp(f"Only {sp:.1f}% of the scene is steeper than 25°; no significant steep clusters.", "steep_areas")
        parts = [f"{c['region'] or 'unnamed area'} near {F.fmt_ll(c['lat'], c['lon'])} ({c['area_m2']/1e4:.1f} ha, up to {c['max_slope']:.0f}°)" for c in cl]
        return _resp(f"{sp:.1f}% of the scene is steeper than 25°. The largest steep zones: " + "; ".join(parts) + ".", "steep_areas", {"clusters": cl}, {"x": cl[0]["x"], "y": cl[0]["y"]})
    if re.search(r"slope", ql):
        if pt and (here or "at" in ql or "point" in ql):
            i = point_info(scene, pt["x"], pt["y"])
            return _resp(f"At the selected point ({F.fmt_ll(i['lat'], i['lon'])}) the elevation is {i['elevation']:.1f} m and the slope is {i['slope_deg']:.1f}° ({i['slope_pct']:.0f}%), facing {i['aspect']} ({i['slope_class'].lower()} terrain).", "slope_point", i, {"x": i["x"], "y": i["y"]})
        s = st["slope"]
        hint = "" if pt else " Select a point on the map and ask again for a local slope."
        return _resp(f"Terrain slope averages {s['mean']:.1f}° (median {s['median']:.1f}°, max {s['max']:.1f}°). {s['classes'][0]['pct']:.0f}% of the area is flat or gently sloping (<5°) and {s['steep_pct']:.1f}% is steeper than 25°.{hint}", "slope_stats", s)
    if re.search(r"coordinate|latitude|longitude|lat/lon|where (am i|is this)|location of", ql):
        if not pt:
            c = st["highest_point"]
            return _resp("No point is selected yet. Click the map or terrain and ask again. The scene centre is " + F.fmt_ll(scene.tf.center["lat"], scene.tf.center["lon"]) + ".", "coords_none")
        i = point_info(scene, pt["x"], pt["y"])
        return _resp(f"The selected point is at {F.fmt_ll(i['lat'], i['lon'])} (local x {i['x']:.0f} m, y {i['y']:.0f} m), elevation {i['elevation']:.1f} m" + (f", inside {i['region']}" if i["region"] else "") + ".", "coords", i, {"x": i["x"], "y": i["y"]})
    if re.search(r"elevation|altitude|how high", ql) and (pt and here):
        i = point_info(scene, pt["x"], pt["y"])
        return _resp(f"Elevation at the selected point is {i['elevation']:.1f} m (surface {i['surface_elevation']:.1f} m) with {i['confidence']*100:.0f}% confidence.", "elevation_point", i, {"x": i["x"], "y": i["y"]})
    if re.search(r"depth", ql):
        d = F.depth_facts(scene)
        return _resp(f"The depth map is the estimator's raw relative output: brighter pixels are higher/nearer, darker are lower. It correlates r = {d['corr']:.2f} with the calibrated DSM. The brightest area is in {d['brightest']['region'] or 'the scene'}, the darkest in {d['darkest']['region'] or 'the scene'}. Buildings appear as sharp bright blocks; {d['low_conf_pct']:.1f}% of pixels have confidence below 60% (mostly water and steep edges). Depth is unitless until GCP calibration turns it into metres.", "depth_map", d)
    if re.search(r"river|water|stream|lake", ql):
        r = F.river_facts(scene)
        if not r:
            return _resp("No open water was detected in this scene.", "water")
        txt = f"{r['name']}: about {r['area_ha']:.1f} ha of water"
        if r.get("length_m"): txt += f", roughly {r['length_m']:.0f} m long and {r['mean_width_m']:.0f} m wide, flowing {r['flow_direction']}"
        if r.get("drop_m") is not None: txt += f" with a modelled drop of ~{r['drop_m']:.1f} m across the scene"
        txt += f". Water-surface elevation is about {r['elev_surface']:.0f} m."
        return _resp(txt, "water", r)
    if re.search(r"road|highway|street", ql):
        feats = scene.roads["features"]
        if not feats: return _resp("No road vector data is available for this project.", "roads")
        by = {}
        for f in feats: by[f["properties"]["class"]] = by.get(f["properties"]["class"], 0) + 1
        new = [f["properties"]["name"] for f in feats if f["properties"].get("year_built", 0) >= 2025]
        return _resp(f"There are {len(feats)} road segments (" + ", ".join(f"{v} {k}" for k, v in by.items()) + f"). Recently built: {', '.join(new) or 'none'}.", "roads")
    if re.search(r"forest|vegetation|tree|land ?cover|crop", ql):
        sh = F.landcover_shares(scene)
        return _resp("Land cover: " + ", ".join(f"{n} {p:.0f}%" for n, p in sh[:5]) + ".", "landcover", dict(sh))
    if re.search(r"gcp|control point|calibrat|residual", ql):
        c = scene.calibration
        if c["mode"] != "gcp": return _resp("The scene is uncalibrated (assumed scale). Add at least 3 GCPs and press Recalibrate.", "calibration", c)
        return _resp(f"Calibration status: {c['status'].replace('_', ' ')}. {c['n_gcp']} GCPs give RMSE {c['rmse']:.2f} m (max {c['max_abs']:.2f} m); elevation = {c['a']:.1f} x relative + {c['b']:.1f}." + (" There are pending GCP changes to apply." if c["pending"] else ""), "calibration", c)
    if re.search(r"accura|error|rmse|mae|iou", ql):
        from .accuracy import compute
        a = compute(scene)
        if not a["available"]: return _resp(a["message"], "accuracy")
        s = a["summary"]
        return _resp(f"Demo/synthetic evaluation: DSM MAE {s['mae_m']:.2f} m, RMSE {s['rmse_m']:.2f} m; building height MAE {s['building_height_mae_m']:.2f} m; footprint IoU {s['footprint_iou']:.2f}. These compare a simulated estimator with synthetic ground truth, not a real model.", "accuracy", s)
    if re.search(r"change|time ?series|2023|2025|2026|quarry|clearing", ql):
        ch = scene.timeseries.get("changes", [])
        if not ch: return _resp("No multi-temporal imagery is available for this project.", "timeseries")
        cats = {}
        for c in ch: cats[c["category"]] = cats.get(c["category"], 0) + 1
        return _resp(f"Between 2023 and 2026 (demo data) there are {len(ch)} recorded changes: " + ", ".join(f"{v} {k.lower()}" for k, v in cats.items()) + ". Open the Time Series page to compare years.", "timeseries", cats)
    if re.search(r"contour", ql):
        return _resp("Contours are derived from the calibrated DEM at 5, 10 or 20 m intervals. Turn them on under Layers in the workspace; index contours are labelled.", "contours")
    if re.search(r"hello|hi\b|hey|help|what can you", ql):
        return _resp("I can answer questions about this scene using its data: highest/lowest points, building heights, slopes and steep areas, coordinates of the selected point, the depth map, the river, calibration and accuracy.", "help")
    return _resp("I couldn't map that to something I can compute from this scene. Try one of the suggestions below.", "fallback", follow=SUGGESTIONS)
