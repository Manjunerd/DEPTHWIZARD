"""Accuracy evaluation. Uses the synthetic ground truth that ships with the demo scene.

These numbers are a *demonstration evaluation of a simulated estimator* - they are NOT real model performance.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

from .scene_store import PRIOR_AB, Scene


def polygon_iou(p, q, res: float = 0.5) -> float:
    xs = [a for a, _ in p + q]; ys = [b for _, b in p + q]
    x0, y0, x1, y1 = min(xs) - 1, min(ys) - 1, max(xs) + 1, max(ys) + 1
    w, h = int((x1 - x0) / res) + 2, int((y1 - y0) / res) + 2

    def m(poly):
        im = Image.new("L", (w, h), 0); ImageDraw.Draw(im).polygon([((x - x0) / res, (y1 - y) / res) for x, y in poly], fill=1); return np.array(im, bool)
    a, b = m(p), m(q)
    return float((a & b).sum() / max((a | b).sum(), 1))


def compute(scene: Scene) -> dict:
    if scene.truth_dsm is None:
        return {"available": False, "label": "No reference data", "message": "This project has no reference DEM/DSM, so accuracy metrics cannot be computed. Add GCPs to calibrate scale; a reference DEM import is planned."}
    dsm, dem, tdsm, tdem = scene.dsm, scene.dem, scene.truth_dsm, scene.truth_dem
    e = dsm - tdsm; ed = dem - tdem
    mae, rmse = float(np.abs(e).mean()), float(np.sqrt((e ** 2).mean()))
    a0, b0 = PRIOR_AB
    e_prior = (a0 * scene.rel_dsm + b0) - tdsm
    regions = []
    for r in scene.meta.get("regions", []):
        x0, y0, x1, y1 = r["bbox"]; c0, c1 = int(x0 / scene.cell), int(x1 / scene.cell); r0, r1 = int((scene.size_m - y1) / scene.cell), int((scene.size_m - y0) / scene.cell)
        sub = e[r0:r1, c0:c1]
        regions.append({"region": r["name"], "mae": float(np.abs(sub).mean()), "rmse": float(np.sqrt((sub ** 2).mean())), "bias": float(sub.mean())})
    hist, edges = np.histogram(np.clip(e, -8, 8), bins=32, range=(-8, 8))
    rows = []
    truth = {t["id"]: t for t in scene.truth_buildings}
    for b in scene.buildings:
        t = truth.get(b["id"])
        if not t:
            continue
        cx, cy = np.mean([p[0] for p in b["footprint"]]), np.mean([p[1] for p in b["footprint"]]); tx, ty = np.mean([p[0] for p in t["footprint"]]), np.mean([p[1] for p in t["footprint"]])
        rows.append({"id": b["id"], "estimated": b["height"], "reference": t["height"], "error": b["height"] - t["height"], "iou": polygon_iou([tuple(p) for p in b["footprint"]], [tuple(p) for p in t["footprint"]]),
                     "centroid_offset_m": float(np.hypot(cx - tx, cy - ty)), "confidence": b["confidence"]})
    he = np.array([r["error"] for r in rows]) if rows else np.zeros(1)
    conf = scene.confidence
    bins = np.linspace(0.3, 1.0, 8); rel = []
    for lo, hi in zip(bins[:-1], bins[1:]):
        m = (conf >= lo) & (conf < hi)
        if m.sum() > 50:
            rel.append({"confidence": float((lo + hi) / 2), "mae": float(np.abs(e[m]).mean()), "share_pct": float(m.mean() * 100)})
    cal = scene.calibration
    return {
        "available": True, "label": "Demo / Synthetic Evaluation", "synthetic": True,
        "disclaimer": "Metrics compare a SIMULATED estimator against synthetic ground truth. They do not represent real model performance.",
        "summary": {"mae_m": mae, "rmse_m": rmse, "dem_mae_m": float(np.abs(ed).mean()), "dem_rmse_m": float(np.sqrt((ed ** 2).mean())),
                    "building_height_mae_m": float(np.abs(he).mean()), "building_height_rmse_m": float(np.sqrt((he ** 2).mean())), "building_height_bias_m": float(he.mean()),
                    "footprint_iou": float(np.mean([r["iou"] for r in rows])) if rows else None, "confidence_mean": float(conf.mean()),
                    "gcp_rmse_m": cal["rmse"], "gcp_count": cal["n_gcp"], "registration_error_m": float(np.mean([r["centroid_offset_m"] for r in rows])) if rows else None},
        "calibration": {"status": cal["status"], "scale": cal["a"], "offset": cal["b"], "mae_before_m": float(np.abs(e_prior).mean()), "mae_after_m": mae, "rmse_before_m": float(np.sqrt((e_prior ** 2).mean())), "rmse_after_m": rmse},
        "regions": regions, "error_histogram": {"edges": edges.tolist(), "counts": hist.tolist()}, "buildings": rows, "reliability": rel, "gcp_residuals": cal["residuals"],
        "version": scene.version,
    }
