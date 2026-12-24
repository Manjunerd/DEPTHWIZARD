"""Time-series metadata (demonstration data)."""
from __future__ import annotations

from collections import defaultdict

from .scene_store import Scene


def get(scene: Scene) -> dict:
    ts = scene.timeseries; years = ts.get("years", [])
    images = {str(y): f"/api/asset/{scene.id}/rgb_{y}?v=1" for y in years} if years else {"current": f"/api/asset/{scene.id}/rgb?v=1"}
    by_cat: dict = defaultdict(lambda: {"count": 0, "area_m2": 0.0})
    by_period: dict = defaultdict(int)
    for c in ts.get("changes", []):
        by_cat[c["category"]]["count"] += 1; by_cat[c["category"]]["area_m2"] += c.get("area_m2", 0); by_period[c["period"]] += 1
    return {"project_id": scene.id, "synthetic": bool(ts.get("synthetic")), "note": ts.get("note", "No multi-temporal imagery available for this project."), "years": years, "images": images,
            "changes": ts.get("changes", []), "summary": {"by_category": dict(by_cat), "by_period": dict(by_period), "total": len(ts.get("changes", []))}, "available": bool(years)}
