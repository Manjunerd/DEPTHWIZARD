"""Building queries + GeoJSON."""
from __future__ import annotations

from .scene_store import Scene


def list_buildings(scene: Scene) -> dict:
    b = scene.buildings
    hs = [x["height"] for x in b]
    return {
        "project_id": scene.id, "version": scene.version, "count": len(b), "synthetic": bool(scene.meta.get("is_synthetic")), "buildings": b,
        "summary": {"mean_height": float(sum(hs) / len(hs)) if hs else 0.0, "max_height": max(hs) if hs else 0.0, "min_height": min(hs) if hs else 0.0,
                    "total_footprint_m2": float(sum(x["area"] for x in b)), "tallest": max(b, key=lambda x: x["height"])["id"] if b else None},
    }


def buildings_geojson(scene: Scene) -> dict:
    feats = []
    for b in scene.buildings:
        props = {k: v for k, v in b.items() if k not in ("footprint", "footprint_lonlat")}
        ring = [list(p) for p in b["footprint_lonlat"]]; ring.append(ring[0])
        feats.append({"type": "Feature", "properties": props, "geometry": {"type": "Polygon", "coordinates": [ring]}})
    return {"type": "FeatureCollection", "name": "buildings", "properties": {"synthetic": bool(scene.meta.get("is_synthetic"))}, "features": feats}
