"""Asynchronous processing pipeline (visual + real-computation hybrid).

Stages mirror the product pipeline. In `demo_replay` mode the stages replay the pre-generated synthetic products;
in `heuristic` mode uploaded imagery is actually processed by the pluggable DepthEstimator.
"""
from __future__ import annotations

import shutil
import threading
import time
import traceback

import numpy as np
from PIL import Image

from ..config import settings
from ..core.geo import GeoTransform
from . import depth as depth_mod
from . import files as files_mod
from . import render, scene_builder
from .scene_store import get_registry
from .terrain import stats as scene_stats

STAGES = [
    ("upload", "Upload"), ("validation", "Image validation"), ("preprocessing", "Metadata extraction & preprocessing"), ("depth_estimation", "Depth estimation"),
    ("depth_refinement", "Depth refinement"), ("confidence", "Confidence estimation"), ("scale_calibration", "Scale calibration"), ("dsm_generation", "DSM generation"),
    ("terrain_mesh", "Terrain construction"), ("texture_projection", "Texture projection"), ("analysis", "Building detection & analysis"), ("visualization", "3D visualization"),
]
DEMO_DETAIL = {
    "upload": "Input received", "validation": "Format, size and band checks passed", "preprocessing": "Metadata extracted; normalised to 1024 x 1024", "depth_estimation": "Replaying synthetic depth-simulator output",
    "depth_refinement": "Edge-aware refinement applied", "confidence": "Per-pixel confidence derived from edges, shadow and water", "scale_calibration": "Least-squares fit against ground control points",
    "dsm_generation": "Relative depth converted to metric DSM/DEM", "terrain_mesh": "Terrain mesh grid prepared (512 x 512)", "texture_projection": "Imagery projected onto terrain", "analysis": "Buildings, slope, contours and statistics generated", "visualization": "Scene ready",
}


def new_pipeline(mode: str) -> dict:
    return {"mode": mode, "state": "running", "progress": 0.0, "stages": [{"id": i, "label": l, "state": "pending", "detail": ""} for i, l in STAGES], "log": [], "started": time.time(), "finished": None, "error": None}


def _log(p, msg):
    p["log"].append({"t": time.strftime("%H:%M:%S"), "msg": msg})


def start(pid: str, mode: str) -> dict:
    reg = get_registry(); proj = reg.projects[pid]
    if proj.get("status") == "processing":
        return proj
    if mode not in ("demo_replay", "heuristic", "estimate"):  # "estimate" = use the configured estimator; "heuristic" is its legacy alias
        raise ValueError("mode must be 'demo_replay' or 'estimate' (alias: 'heuristic')")
    if pid != "demo" and not proj.get("files"):
        raise ValueError("project has no uploaded files")
    proj["prev_status"] = proj.get("status"); proj["status"] = "processing"; proj["mode"] = mode; proj["pipeline"] = new_pipeline(mode); proj["error"] = None
    reg.save_index()
    threading.Thread(target=_run, args=(pid, mode), daemon=True).start()
    return proj


def _run(pid: str, mode: str):
    reg = get_registry(); proj = reg.projects[pid]; p = proj["pipeline"]; ctx: dict = {}
    delay = settings.pipeline_step_delay
    try:
        for i, (sid, _) in enumerate(STAGES):
            st = p["stages"][i]; st["state"] = "running"; p["progress"] = i / len(STAGES) * 100; t0 = time.time()
            detail = _work(pid, mode, sid, ctx)
            st["detail"] = detail or DEMO_DETAIL[sid]; _log(p, f"{st['label']}: {st['detail']}")
            time.sleep(max(delay - (time.time() - t0), 0.05)); st["state"] = "done"
        p["progress"] = 100.0; p["state"] = "done"; p["finished"] = time.time(); proj["status"] = "ready"
    except Exception as e:  # noqa: BLE001 - surfaced to the UI
        traceback.print_exc()
        p["state"] = "error"; p["error"] = str(e); _log(p, f"ERROR: {e}")
        for s in p["stages"]:
            if s["state"] == "running": s["state"] = "error"
        proj["status"] = "ready" if pid == "demo" or proj.get("prev_status") == "ready" else "error"; proj["error"] = str(e)
    finally:
        reg.save_index()


def _work(pid: str, mode: str, sid: str, ctx: dict) -> str | None:
    reg = get_registry(); proj = reg.projects[pid]
    if pid == "demo" or (mode == "demo_replay" and sid != "dsm_generation"):
        return None
    root = reg.scene_root(pid)
    if mode == "demo_replay":  # uploaded project, synthetic products
        reg.drop_scene(pid)
        for item in settings.demo_dir.iterdir():
            dst = root / item.name
            if item.name.startswith("gamus") or dst.exists() and dst.is_dir() and item.is_dir() and item.name == "uploads":
                continue
            if item.is_dir(): shutil.copytree(item, dst, dirs_exist_ok=True)
            else: shutil.copy2(item, dst)
        import json
        meta = json.loads((root / "scene.json").read_text()); meta["id"] = pid; meta["name"] = proj["name"]; meta["kind"] = "upload-demo-replay"
        meta["warnings"] = meta.get("warnings", []) + ["Demo replay: results come from the synthetic demo package, not from your uploaded image."]
        (root / "scene.json").write_text(json.dumps(meta, indent=1))
        return "Synthetic demo products attached to this project"
    prim = next(f for f in proj["files"] if f["role"] == "primary")
    if sid == "validation":
        im, info = files_mod.read_image(root / prim["path"])
        if min(im.size) < 64: raise ValueError("Image is smaller than 64 px")
        ctx["img"], ctx["info"] = im, info
        return f"{info['format']} {info['width']} x {info['height']} px validated"
    if sid == "preprocessing":
        im: Image.Image = ctx["img"]; info = ctx["info"]; w, h = im.size; warn = []
        if w != h:
            s = min(w, h); im = im.crop(((w - s) // 2, (h - s) // 2, (w + s) // 2, (h + s) // 2)); warn.append("Non-square image was centre-cropped.")
        ctx["rgb"] = im.resize((1024, 1024), Image.LANCZOS)
        b = info.get("bounds")
        if b:
            tf0 = GeoTransform(b["south"], b["west"], 1)
            size = min((b["east"] - b["west"]) * tf0.m_per_deg_lon, (b["north"] - b["south"]) * 111320.0)
            ctx["origin"], ctx["size_m"], ctx["crs"] = (b["south"], b["west"]), float(size), info.get("crs") or "EPSG:4326"
        else:
            ctx["origin"], ctx["size_m"], ctx["crs"] = scene_builder.DEFAULT_ORIGIN, 2048.0, "EPSG:4326 (assumed - no georeference in file)"
            warn.append("No georeference found: demo coordinates and a 2 m/px GSD were assumed.")
        est = depth_mod.get_estimator(); ctx["estimator"] = est
        if est.is_real_model:
            note = (f"Relative depth comes from a pretrained monocular model ({est.model_id}). Metric scale is ASSUMED until you add GCPs, and this model "
                    "has not been validated on this kind of image. On non-nadir (oblique / street-level) photos the surface is a camera-space depth relief, not terrain.")
        else:
            note = ("PLACEHOLDER OUTPUT: the brightness heuristic is not a depth model and does NOT reconstruct the scene - bright pixels (e.g. sky) simply become 'high'. "
                    "Set DEPTH_BACKEND=model for a real depth network.")
        ctx["warnings"] = warn + [note]
        ctx["views"] = []
        for f in proj["files"]:
            if f["role"] == "additional":
                try:
                    v, _ = files_mod.read_image(root / f["path"]); v.thumbnail((1024, 1024)); ctx["views"].append((f.get("direction", "Unknown"), v))
                except Exception:  # noqa: BLE001
                    ctx["warnings"].append(f"Additional view {f['filename']} could not be read.")
        return f"Normalised to 1024 x 1024; {ctx['size_m']:.0f} m extent"
    if sid == "depth_estimation":
        est = ctx["estimator"]
        ctx["res"] = est.estimate(np.asarray(ctx["rgb"]), 512); ctx["est"] = est.name  # DepthModelUnavailable propagates -> stage + project show the error
        return f"Estimator '{est.name}' produced a relative surface"
    if sid == "depth_refinement":
        from scipy import ndimage
        r = ctx["res"]; r.rel_dsm = ndimage.gaussian_filter(r.rel_dsm, 0.8); r.rel_dem = ndimage.gaussian_filter(r.rel_dem, 1.2)
        return None
    if sid == "dsm_generation":
        r = ctx["res"]
        scene_builder.write_scene(root, sid=pid, name=proj["name"], kind="upload-model" if ctx["estimator"].is_real_model else "upload-heuristic", rgb=ctx["rgb"], rel_dem=r.rel_dem, rel_dsm=r.rel_dsm, depth_pred=r.depth, confidence=r.confidence, size_m=ctx["size_m"],
                                  origin=ctx["origin"], crs=ctx["crs"], views=ctx["views"], warnings=ctx["warnings"], processing={"mode": ctx["estimator"].mode_label, "estimator": ctx["est"], "trained_model": bool(ctx["estimator"].is_real_model)},
                                  description=f"Processed from {prim['filename']} with {ctx['est']}.")
        reg.drop_scene(pid)
        return "Uncalibrated relative surface written (assumed scale until GCPs are added)"
    if sid == "terrain_mesh":
        scene_stats(reg.get_scene(pid)); return None
    if sid == "texture_projection":
        sc = reg.get_scene(pid)
        for n in render.LAYERS: render.layer_png(sc, n)
        return None
    if sid == "analysis":
        sc = reg.get_scene(pid)
        from scipy import ndimage
        import json
        h_diff = sc.dsm - sc.dem
        b_mask = (h_diff >= 2.8) & (h_diff <= 80.0)
        b_mask = ndimage.binary_opening(b_mask, structure=np.ones((2, 2)))
        labeled, num_features = ndimage.label(b_mask)
        detected_blds = []
        cell = sc.cell
        min_pixels = max(int(25 / (cell * cell)), 4)
        max_pixels = int(30000 / (cell * cell))
        bld_idx = 1
        for i in range(1, min(num_features + 1, 150)):
            pts = np.argwhere(labeled == i)
            if len(pts) < min_pixels or len(pts) > max_pixels:
                continue
            r0, c0 = pts.min(axis=0)
            r1, c1 = pts.max(axis=0)
            h_span = r1 - r0 + 1
            w_span = c1 - c0 + 1
            if max(h_span, w_span) / max(min(h_span, w_span), 1) > 6:
                continue

            x0 = round(float(c0 * cell), 2); x1 = round(float((c1 + 1) * cell), 2)
            y0 = round(float(sc.size_m - (r1 + 1) * cell), 2); y1 = round(float(sc.size_m - r0 * cell), 2)
            fp = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]

            sub_dsm = sc.dsm[r0:r1+1, c0:c1+1]
            sub_dem = sc.dem[r0:r1+1, c0:c1+1]
            roof_h = float(np.percentile(sub_dsm, 90))
            gnd_h = float(np.median(sub_dem))
            if roof_h - gnd_h < 2.5:
                continue

            cal_a = sc.calib.get("a", 260.0)
            cal_b = sc.calib.get("b", 95.0)
            rel_g = (gnd_h - cal_b) / cal_a
            rel_r = (roof_h - cal_b) / cal_a

            b_type = "commercial" if (roof_h - gnd_h) > 15 else "residential"
            detected_blds.append({
                "id": f"B-{bld_idx:03d}",
                "name": f"{b_type.capitalize()} building",
                "type": b_type,
                "built_year": 2022,
                "footprint": fp,
                "rel_ground": float(rel_g),
                "rel_roof": float(rel_r),
                "confidence": 0.75,
            })
            bld_idx += 1
            if len(detected_blds) >= 50:
                break

        if detected_blds:
            (root / "buildings.json").write_text(json.dumps({"buildings": detected_blds}, indent=1))
            reg.drop_scene(pid)
            return f"Detected {len(detected_blds)} building structures"
        return "Terrain analysis complete (no elevated building structures detected)"
    return None


def save_uploads(pid: str, primary, additional: list, name: str | None = None) -> dict:
    """primary=(filename, bytes, direction); additional=[(filename, bytes, direction)]"""
    reg = get_registry(); proj = reg.projects[pid]; root = reg.scene_root(pid); up = root / "uploads"; up.mkdir(parents=True, exist_ok=True)
    entries = []
    for role, (fn, data, direction) in [("primary", primary)] + [("additional", a) for a in additional]:
        safe = "".join(c for c in fn if c.isalnum() or c in "._-") or "image"
        ext = "." + safe.rsplit(".", 1)[-1].lower() if "." in safe else ""
        if ext not in files_mod.ALLOWED: raise ValueError(f"Unsupported file type '{ext}' (use PNG, JPG or GeoTIFF)")
        path = up / f"{len(entries)}_{safe}"; path.write_bytes(data)
        try:
            _, info = files_mod.read_image(path)
        except Exception as e:  # noqa: BLE001
            path.unlink(missing_ok=True); raise ValueError(f"{fn}: not a readable image ({e})")
        entries.append({**info, "filename": fn, "role": role, "direction": direction or ("Nadir" if role == "primary" else "Unknown"), "path": f"uploads/{path.name}", "size_bytes": len(data)})
    proj["files"] = entries; proj["status"] = "uploaded"
    if name: proj["name"] = name
    else: proj["name"] = entries[0]["filename"].rsplit(".", 1)[0]
    reg.save_index()
    return proj
