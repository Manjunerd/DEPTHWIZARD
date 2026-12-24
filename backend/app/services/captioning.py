"""Query-aware scene captioning (rule-based, computed from the scene data)."""
from __future__ import annotations

import re

import numpy as np

from . import analysis_facts as F
from .scene_store import Scene
from .terrain import stats as scene_stats

LABEL = "AI-generated / demo analysis (rule-based, computed from the loaded scene)"


def _lc(sh, n=3):
    return ", ".join(f"{name} ({p:.0f}%)" for name, p in sh[:n])


def caption(scene: Scene, query: str, point: dict | None = None, building_id: str | None = None) -> dict:
    q = query.lower(); st = scene_stats(scene); parts: list[str] = []; focus: list[str] = []
    around = re.search(r"(around|near|surrounding|next to)\b.*building", q)
    if re.search(r"terrain|elevation|relief|landscape", q) or around:
        focus.append("terrain")
        if around and scene.buildings:
            bm = F.buffer_mask(scene, 60); f = F.mask_facts(scene, bm)
            parts.append(f"Within about 60 m of the buildings the ground lies between {f['elev_min']:.0f} and {f['elev_max']:.0f} m (mean {f['elev_mean']:.0f} m) and is {'nearly level' if f['slope_mean'] < 4 else 'gently sloping' if f['slope_mean'] < 10 else 'sloping'} at {f['slope_mean']:.1f}° on average, with a maximum of {f['slope_max']:.0f}°. Surface cover there is mostly {_lc(f['landcover'])}.")
        else:
            d = st["dem"]
            parts.append(f"The terrain spans {d['min']:.0f}-{d['max']:.0f} m: " + "; ".join(f"{r['name']} {r['elev_min']:.0f}-{r['elev_max']:.0f} m (mean slope {r['mean_slope']:.0f}°)" for r in st["regions"]) + ".")
    if re.search(r"building|structure|settlement|roof|urban", q):
        focus.append("buildings")
        b = st["buildings"]
        if b["count"]:
            tall = scene.building(b["tallest"]); cx = np.mean([x["centroid"][0] for x in scene.buildings]); cy = np.mean([x["centroid"][1] for x in scene.buildings])
            lo = sum(1 for x in scene.buildings if x["height"] < 10); hi = sum(1 for x in scene.buildings if x["height"] >= 20)
            parts.append(f"{b['count']} buildings were detected, clustered around ({cx:.0f} m E, {cy:.0f} m N). Most are low-rise: {lo} are under 10 m and {hi} reach 20 m or more. The tallest, {tall['id']}, is {tall['height']:.1f} m. Average height is {b['mean_height']:.1f} m; total footprint {b['total_footprint_m2']:.0f} m².")
        else:
            parts.append("No buildings were detected for this project.")
    if re.search(r"slope|steep|gradient", q):
        focus.append("slopes")
        s = st["slope"]; cl = F.steep_clusters if False else None
        from .slope import steep_clusters
        c = steep_clusters(scene, 25, 1)
        parts.append(f"Slopes average {s['mean']:.1f}° with {s['classes'][0]['pct']:.0f}% of the scene below 5°. {s['steep_pct']:.1f}% exceeds 25°" + (f", concentrated in {c[0]['region'] or 'one zone'} where slopes reach {c[0]['max_slope']:.0f}°." if c else "."))
    if re.search(r"river|water|stream|flood", q):
        focus.append("water")
        r = F.river_facts(scene)
        parts.append((f"{r['name']} crosses the scene" + (f" for about {r['length_m']:.0f} m at roughly {r['mean_width_m']:.0f} m wide" if r.get("length_m") else "") + f", with its surface near {r['elev_surface']:.0f} m in the lowest part of the terrain. Low-lying floodplain either side is the area most exposed to flooding." ) if r else "No open water was detected.")
    if re.search(r"high|hill|peak|summit|upland|elevated", q):
        focus.append("high ground")
        cl = F.high_ground_clusters(scene, 2)
        parts.append(("High ground (upper third of the elevation range): " + "; ".join(f"{c['region'] or 'area'} near {F.fmt_ll(c['lat'], c['lon'])}, {c['area_ha']:.0f} ha, up to {c['max_elev']:.0f} m" for c in cl) + ".") if cl else "There is no distinct high ground in this scene.")
    if re.search(r"vegetation|forest|tree|crop|green|land ?cover", q):
        focus.append("land cover")
        parts.append("Land cover is dominated by " + _lc(F.landcover_shares(scene), 4) + ".")
    if re.search(r"road|highway|street", q):
        focus.append("roads")
        parts.append(f"{len(scene.roads['features'])} road segments are mapped, including bridges over the river where applicable.")
    if not parts:
        d = st["dem"]; b = st["buildings"]
        focus.append("overview")
        parts.append(f"This {scene.size_m/1000:.1f} km x {scene.size_m/1000:.1f} km scene covers terrain from {d['min']:.0f} to {d['max']:.0f} m. " + (f"It contains {b['count']} buildings (mean {b['mean_height']:.1f} m), " if b["count"] else "No buildings were detected; ") + f"land cover is mainly {_lc(F.landcover_shares(scene), 3)}. Average slope is {st['slope']['mean']:.1f}°.")
    if building_id and (bd := scene.building(building_id)):
        parts.append(f"The selected building {bd['id']} stands {bd['height']:.1f} m above ground at {bd['ground_elevation']:.0f} m.")
    if point:
        from .slope import point_info
        i = point_info(scene, point["x"], point["y"])
        parts.append(f"At the selected point the elevation is {i['elevation']:.0f} m, slope {i['slope_deg']:.0f}° facing {i['aspect']}, over {i['landcover']}.")
    return {"caption": " ".join(parts), "focus": focus, "label": LABEL, "ai_generated": True, "query": query}
