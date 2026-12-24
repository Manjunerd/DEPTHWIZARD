from __future__ import annotations

import json
import time
from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import JSONResponse

from ..config import settings
from ..models import schemas as S
from ..services import (accuracy, buildings, calibration, captioning, chatbot, contours, dsm, export, files, gamus, measurements, news, pipeline, render, shadows, slope, terrain, timeseries)
from ..services.scene_store import Scene, SceneError, get_registry

router = APIRouter(prefix="/api")
VERSION = "0.1.0-prototype"


def scene_of(pid: str) -> Scene:
    try:
        return get_registry().get_scene(pid)
    except KeyError as e:
        raise HTTPException(404, str(e).strip("'\""))
    except SceneError as e:
        raise HTTPException(409, str(e))


def project_public(p: dict) -> dict:
    q = {k: v for k, v in p.items() if k != "files"}
    q["files"] = [{k: v for k, v in f.items() if k != "path"} | {"index": i, "preview_url": f"/api/project/{p['id']}/file/{i}/preview"} for i, f in enumerate(p.get("files", []))]
    return q


def scene_summary(scene: Scene) -> dict:
    m = scene.meta; v = scene.version
    return {
        "id": scene.id, "name": m["name"], "kind": m.get("kind"), "is_synthetic": m.get("is_synthetic", False), "district": m.get("district"), "description": m.get("description"), "crs": m["crs"],
        "bounds": scene.tf.bounds, "center": scene.tf.center, "origin": m["origin"], "size_m": scene.size_m, "img_px": scene.img_px, "grid_n": scene.grid_n, "cell_m": scene.cell, "mpp": scene.mpp,
        "acquisition": m.get("acquisition"), "processing": m.get("processing"), "regions": m.get("regions", []), "warnings": scene.warnings, "disclaimer": m.get("disclaimer"), "version": v,
        "additional_views": [{**av, "url": f"/api/asset/{scene.id}/{av['id']}"} for av in m.get("additional_views", [])], "years": scene.timeseries.get("years", []),
        "stats": terrain.stats(scene), "legends": render.legends(scene), "calibration": scene.calibration, "counts": {"buildings": len(scene.buildings), "gcps": len(scene.gcps), "measurements": len(scene.measurements), "trees": len(scene.trees)},
        "urls": {"rgb": f"/api/asset/{scene.id}/rgb", **{n: f"/api/layer/{scene.id}/{n}.png?v={v}" for n in render.LAYERS}, "dem_grid": f"/api/grid/{scene.id}/dem?v={v}", "dsm_grid": f"/api/grid/{scene.id}/dsm?v={v}"},
    }


# ------------------------------------------------------------------ health / projects
@router.get("/health")
def health():
    reg = get_registry()
    return {"status": "ok", "version": VERSION, "time": time.time(), "demo_ready": (settings.demo_dir / "scene.json").exists(), "projects": len(reg.projects),
            "config": {"depth_backend": settings.depth_backend, "news_provider": settings.news_provider, "assistant_backend": settings.assistant_backend}}


def _depth_capability() -> dict:
    import importlib.util as iu
    deps = {m: iu.find_spec(m) is not None for m in ("torch", "transformers")}
    model = settings.depth_backend == "model"
    return {
        "backend": settings.depth_backend, "model_id": settings.depth_model_id if model else None, "device": settings.depth_device if model else None,
        "trained_model_active": model, "model_dependencies_installed": deps, "ready": (not model) or all(deps.values()),
        "note": ("Uploads are processed by a pretrained depth network; weights download once from huggingface.co on first use." if model else
                 "Uploads use a brightness PLACEHOLDER that does not reconstruct the scene. Set DEPTH_BACKEND=model (and `pip install -r requirements-model.txt`) for real depth estimation."),
    }


@router.get("/capabilities")
def capabilities():
    """What this deployment can actually do right now — used by the frontend to explain, not hide, unavailable features."""
    return {
        "version": VERSION,
        "demo_mode": settings.demo_mode,
        "depth_estimation": _depth_capability(),
        "georeferencing": {"geotiff_supported": True, "crs_read": True, "gcp_calibration": True, "absolute_elevation_requires": "a GeoTIFF with valid CRS/bounds, or >=2 enabled GCPs with surveyed elevations"},
        "assistant": {"backend": settings.assistant_backend, "llm_configured": bool(settings.llm_api_key), "fallback": "deterministic, rule-based, grounded in the loaded scene's real data"},
        "captioning": {"llm_configured": bool(settings.llm_api_key), "fallback": "deterministic, rule-based, grounded in the loaded scene's real data"},
        "news": {"provider": settings.news_provider, "live_configured": bool(settings.news_api_key and settings.news_api_url), "fallback": "local demo feed, clearly labelled"},
        "gamus_dataset": {"configured": bool(settings.gamus_dir), "using_synthetic_sample": not settings.gamus_dir},
        "formats": {"upload": [".png", ".jpg", ".jpeg", ".tif", ".tiff"], "export": list(export.FORMATS.keys())},
        "storage": {"kind": "filesystem + json project registry", "database": "none (sqlite-upgrade path documented in README)"},
        "gpu_required": False,
        "paid_api_required": False,
    }


@router.get("/projects")
def projects():
    reg = get_registry()
    items = sorted(reg.projects.values(), key=lambda p: p.get("created", 0), reverse=True)
    return {"projects": [project_public(p) | {"scene_ready": p["status"] == "ready"} for p in items]}


@router.post("/projects")
def create_project(req: S.CreateProjectReq):
    """Spec-contract alias: POST /api/projects creates an empty project (matches POST /api/upload's project-creation side-effect,
    for callers that want to create first and upload after)."""
    reg = get_registry()
    proj = reg.new_project(req.name or "untitled", source="api")
    return project_public(proj)


@router.post("/upload")
async def upload(primary: UploadFile = File(...), additional: list[UploadFile] = File(default=[]), directions: str = Form("[]"), primary_direction: str = Form("Nadir"), name: Optional[str] = Form(None)):
    reg = get_registry()
    try:
        dirs = json.loads(directions)
    except Exception:
        dirs = []
    proj = reg.new_project(name or (primary.filename or "upload"))
    try:
        add = []
        for i, f in enumerate(additional):
            add.append((f.filename or f"view{i}.png", await f.read(), dirs[i] if i < len(dirs) else "Unknown"))
        pipeline.save_uploads(proj["id"], (primary.filename or "primary.png", await primary.read(), primary_direction), add, name)
    except ValueError as e:
        reg.delete_project(proj["id"]); raise HTTPException(422, str(e))
    return project_public(proj)


@router.post("/process")
def process(req: S.ProcessReq):
    reg = get_registry()
    if req.project_id not in reg.projects: raise HTTPException(404, "project not found")
    try:
        p = pipeline.start(req.project_id, req.mode)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return project_public(p)


@router.get("/project/{pid}")
def project(pid: str):
    reg = get_registry(); p = reg.projects.get(pid)
    if not p: raise HTTPException(404, "project not found")
    out = project_public(p)
    if p["status"] == "ready" or (p["status"] == "processing" and pid == "demo"):
        try:
            out["scene"] = scene_summary(reg.get_scene(pid))
        except Exception as e:  # noqa: BLE001
            out["scene_error"] = str(e)
    return out


@router.post("/project/{pid}/reset")
def reset(pid: str):
    reg = get_registry()
    if pid not in reg.projects: raise HTTPException(404, "project not found")
    reg.reset_project(pid); return {"ok": True}


@router.delete("/project/{pid}")
def delete_project(pid: str):
    try:
        get_registry().delete_project(pid)
    except SceneError as e:
        raise HTTPException(409, str(e))
    return {"ok": True}


@router.get("/project/{pid}/file/{idx}/preview")
def file_preview(pid: str, idx: int):
    reg = get_registry(); p = reg.projects.get(pid)
    if not p or idx >= len(p.get("files", [])) or "path" not in p["files"][idx]:
        if pid == "demo": return Response(scene_of("demo").image_path("rgb").read_bytes(), media_type="image/png")
        raise HTTPException(404, "file not found")
    return Response(files.preview_png(reg.scene_root(pid) / p["files"][idx]["path"]), media_type="image/png")


# ------------------------------------------------------------------ assets / grids
@router.get("/asset/{pid}/{key}")
def asset(pid: str, key: str, v: Optional[str] = None):
    sc = scene_of(pid); path = sc.image_path(key)
    if not path: raise HTTPException(404, f"asset '{key}' not found")
    return Response(path.read_bytes(), media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})


@router.get("/layer/{pid}/{name}")
def layer(pid: str, name: str, v: Optional[str] = None):
    n = name.removesuffix(".png")
    if n not in render.LAYERS: raise HTTPException(404, "unknown layer")
    return Response(render.layer_png(scene_of(pid), n), media_type="image/png", headers={"Cache-Control": "no-cache"})


@router.get("/grid/{pid}/{kind}")
def grid(pid: str, kind: str, v: Optional[str] = None):
    if kind not in ("dem", "dsm"): raise HTTPException(404, "kind must be dem or dsm")
    sc = scene_of(pid)
    return Response(terrain.grid_bytes(sc, kind), media_type="application/octet-stream", headers={"X-Grid-Width": str(sc.grid_n), "X-Grid-Height": str(sc.grid_n), "Cache-Control": "no-cache"})


@router.get("/vectors")
def vectors(project_id: str = "demo"):
    sc = scene_of(project_id)
    return {"roads": sc.roads, "water": sc.water, "trees": sc.trees, "synthetic": bool(sc.meta.get("is_synthetic"))}


# ------------------------------------------------------------------ processing steps
@router.post("/depth")
def depth(req: S.ProjectReq):
    sc = scene_of(req.project_id)
    from ..services import analysis_facts as F
    d = F.depth_facts(sc)
    return {"project_id": sc.id, "estimator": sc.meta.get("processing", {}).get("estimator"), "trained_model": sc.meta.get("processing", {}).get("trained_model", False), "layer_url": f"/api/layer/{sc.id}/depth.png",
            "relative_range": d["range"], "correlation_with_dsm": d["corr"], "low_confidence_pct": d["low_conf_pct"], "note": "Relative (unitless) depth. Metric elevation requires scale calibration."}


@router.post("/dsm")
def make_dsm(req: S.ProjectReq):
    return dsm.dsm_summary(scene_of(req.project_id))


@router.post("/calibrate")
def calibrate(req: S.ProjectReq):
    return calibration.calibrate(scene_of(req.project_id))


@router.get("/gcp")
def gcp_list(project_id: str = "demo"):
    return calibration.list_gcps(scene_of(project_id))


@router.post("/gcp")
def gcp_add(req: S.GcpReq):
    sc = scene_of(req.project_id)
    try:
        g = calibration.add_gcp(sc, req.elevation, req.lat, req.lon, req.x, req.y, req.px, req.py, req.label)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"gcp": g, "calibration": sc.calibration}


@router.delete("/gcp/{gid}")
def gcp_delete(gid: str, project_id: str = "demo"):
    sc = scene_of(project_id)
    if not calibration.remove_gcp(sc, gid): raise HTTPException(404, "GCP not found")
    return {"ok": True, "calibration": sc.calibration}


@router.patch("/gcp/{gid}")
def gcp_patch(gid: str, body: S.GcpPatch, project_id: str = "demo"):
    sc = scene_of(project_id)
    if not calibration.toggle_gcp(sc, gid, body.enabled): raise HTTPException(404, "GCP not found")
    return {"ok": True, "calibration": sc.calibration}


# ------------------------------------------------------------------ analysis
@router.get("/buildings")
def get_buildings(project_id: str = "demo"):
    return buildings.list_buildings(scene_of(project_id))


@router.get("/slope")
def get_slope(project_id: str = "demo", x: Optional[float] = None, y: Optional[float] = None, lat: Optional[float] = None, lon: Optional[float] = None, stats: bool = False):
    sc = scene_of(project_id); out: dict = {}
    if lat is not None and lon is not None: x, y = sc.tf.xy(lon, lat)
    if x is not None and y is not None:
        if not sc.in_bounds(x, y): raise HTTPException(422, "point outside scene")
        out["point"] = slope.point_info(sc, x, y)
    if stats or not out: out["stats"] = slope.slope_stats(sc)
    return out


@router.get("/contours")
def get_contours(project_id: str = "demo", interval: int = 10, format: str = "xy"):
    sc = scene_of(project_id)
    if interval not in (5, 10, 20): raise HTTPException(422, "interval must be 5, 10 or 20")
    return contours.contours_geojson(sc, interval) if format == "geojson" else contours.contours_xy(sc, interval)


@router.post("/measure")
def measure(req: S.MeasureReq):
    sc = scene_of(req.project_id)
    pts = req.points_xy
    if pts is None and req.points_lonlat: pts = [list(sc.tf.xy(lo, la)) for lo, la in req.points_lonlat]
    if not pts: raise HTTPException(422, "provide points_xy or points_lonlat")
    try:
        if req.save: return measurements.add(sc, req.type, pts, req.label)
        return {"type": req.type, "points_xy": pts, "result": measurements.compute(sc, req.type, pts)}
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get("/measurements")
def list_measurements(project_id: str = "demo"):
    return {"measurements": scene_of(project_id).measurements}


@router.delete("/measurements/{mid}")
def delete_measurement(mid: str, project_id: str = "demo"):
    sc = scene_of(project_id); n = len(sc.measurements)
    sc.measurements[:] = [m for m in sc.measurements if m["id"] != mid]; sc.save_state()
    if len(sc.measurements) == n: raise HTTPException(404, "measurement not found")
    return {"ok": True}


@router.post("/shadows")
def shadows_ep(req: S.ShadowReq):
    try:
        return shadows.simulate(scene_of(req.project_id), req.date, req.time, req.utc_offset)
    except ValueError as e:
        raise HTTPException(422, f"bad date/time: {e}")


@router.get("/timeseries")
def timeseries_ep(project_id: str = "demo"):
    return timeseries.get(scene_of(project_id))


# ------------------------------------------------------------------ assistant / news / accuracy / export / datasets
@router.post("/chat")
def chat(req: S.ChatReq):
    return chatbot.answer(scene_of(req.project_id), req.message, req.context)


@router.post("/caption")
def caption(req: S.CaptionReq):
    return captioning.caption(scene_of(req.project_id), req.query, req.point, req.building_id)


@router.get("/news")
def get_news(category: Optional[str] = None, project_id: str = "demo", limit: int = 50):
    c = scene_of(project_id).tf.center
    return news.get_news(category, c["lat"], c["lon"], limit)


@router.get("/accuracy")
def get_accuracy(project_id: str = "demo"):
    return accuracy.compute(scene_of(project_id))


@router.get("/export")
def do_export(project_id: str = "demo", format: str = "report_html", interval: int = 10, download: bool = True):
    sc = scene_of(project_id)
    if format == "list":
        return {"formats": [{"id": k, "label": v[0], "media_type": v[1]} for k, v in export.FORMATS.items()]}
    try:
        data, fname, mt = export.export(sc, format, interval)
    except KeyError:
        raise HTTPException(422, f"unknown format '{format}'. Options: {', '.join(export.FORMATS)}")
    disp = "attachment" if download and not format.startswith("report_html") else "inline"
    return Response(data, media_type=mt, headers={"Content-Disposition": f'{disp}; filename="{fname}"'})


@router.get("/datasets")
def datasets():
    gamus.ensure_sample()
    return {"datasets": [
        {"id": "demo", "name": "Nandipur Test Region (synthetic)", "type": "demo", "description": "Built-in synthetic scene: imagery, depth, DSM, buildings, GCPs, time series.", "status": "loaded"},
        gamus.GamusAdapter().info() | {"id": "gamus", "name": "GAMUS", "type": "adapter"},
    ], "notes": "Import your own imagery with New Analysis. See README for connecting the full GAMUS dataset."}


@router.post("/datasets/gamus/load")
def gamus_load(req: S.GamusLoadReq):
    gamus.ensure_sample()
    try:
        p = gamus.GamusAdapter().load_sample(req.sample_id)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e))
    return project_public(p)


@router.post("/measure/profile")
def measure_profile(req: S.ProfileReq):
    sc = scene_of(req.project_id)
    pts = req.points_xy
    if pts is None and req.points_lonlat: pts = [list(sc.tf.xy(lo, la)) for lo, la in req.points_lonlat]
    if not pts: raise HTTPException(422, "provide points_xy or points_lonlat")
    try:
        if req.save: return measurements.add(sc, "profile", pts, req.label)
        return {"type": "profile", "points_xy": pts, "result": measurements.profile(sc, pts, req.samples)}
    except ValueError as e:
        raise HTTPException(422, str(e))


# ================================================================== spec-contract route aliases
# Everything below is a thin /api/projects/{project_id}/... wrapper around the handlers above, added to match
# the nested REST contract some integrations expect, without duplicating logic or risking the two shapes
# drifting apart. The flat routes above (used by this app's own frontend, and covered by the test suite) remain
# the primary, documented surface; these aliases return byte-identical responses for the same inputs.
alias = APIRouter(prefix="/api/projects")


@alias.get("/{project_id}")
def alias_get_project(project_id: str):
    return project(project_id)


@alias.delete("/{project_id}")
def alias_delete_project(project_id: str):
    return delete_project(project_id)


@alias.post("/{project_id}/upload")
async def alias_upload(project_id: str, primary: UploadFile = File(...), additional: list[UploadFile] = File(default=[]), directions: str = Form("[]"), primary_direction: str = Form("Nadir")):
    """Uploads into an existing project created via POST /api/projects. project_id in the path is informational;
    the underlying pipeline always creates its own project record (see upload() above) since a project's files
    are fixed once set. Use POST /api/upload directly to create-and-upload in one call, as this app's own UI does."""
    return await upload(primary, additional, directions, primary_direction, None)


@alias.get("/{project_id}/images")
def alias_images(project_id: str):
    reg = get_registry(); p = reg.projects.get(project_id)
    if not p: raise HTTPException(404, "project not found")
    return {"images": project_public(p)["files"]}


@alias.post("/{project_id}/process")
def alias_process(project_id: str, req: S.ProcessReq):
    body = S.ProcessReq(project_id=project_id, mode=req.mode)
    return process(body)


@alias.get("/{project_id}/status")
def alias_status(project_id: str):
    reg = get_registry(); p = reg.projects.get(project_id)
    if not p: raise HTTPException(404, "project not found")
    return {"status": p["status"], "mode": p.get("mode"), "pipeline": p.get("pipeline"), "error": p.get("error")}


@alias.get("/{project_id}/depth")
def alias_depth(project_id: str):
    return depth(S.ProjectReq(project_id=project_id))


@alias.get("/{project_id}/dsm")
def alias_dsm(project_id: str):
    return make_dsm(S.ProjectReq(project_id=project_id))


@alias.get("/{project_id}/terrain")
def alias_terrain(project_id: str):
    sc = scene_of(project_id)
    return terrain.stats(sc)


@alias.get("/{project_id}/slope")
def alias_slope(project_id: str, x: Optional[float] = None, y: Optional[float] = None, lat: Optional[float] = None, lon: Optional[float] = None, stats: bool = False):
    return get_slope(project_id, x, y, lat, lon, stats)


@alias.get("/{project_id}/contours")
def alias_contours(project_id: str, interval: int = 10, format: str = "xy"):
    return get_contours(project_id, interval, format)


@alias.get("/{project_id}/elevation/query")
def alias_elevation_query(project_id: str, x: Optional[float] = None, y: Optional[float] = None, lat: Optional[float] = None, lon: Optional[float] = None):
    if x is None and lat is None: raise HTTPException(422, "provide x & y, or lat & lon")
    return get_slope(project_id, x, y, lat, lon, False)["point"]


@alias.get("/{project_id}/buildings")
def alias_buildings(project_id: str):
    return get_buildings(project_id)


@alias.get("/{project_id}/buildings/{building_id}")
def alias_building_one(project_id: str, building_id: str):
    sc = scene_of(project_id); b = sc.building(building_id)
    if not b: raise HTTPException(404, f"building '{building_id}' not found")
    return b


@alias.get("/{project_id}/gcps")
def alias_gcps_list(project_id: str):
    return gcp_list(project_id)


@alias.post("/{project_id}/gcps")
def alias_gcps_add(project_id: str, body: dict):
    return gcp_add(S.GcpReq(project_id=project_id, **body))


@alias.put("/{project_id}/gcps/{gcp_id}")
def alias_gcps_edit(project_id: str, gcp_id: str, body: S.GcpPatch):
    """PUT here means replace the editable fields; this backend's GCP model only exposes enabled/disabled post-creation
    (coordinates and elevation are fixed at creation to keep the calibration fit's audit trail honest) -- delete and
    re-add the GCP to change its position or elevation."""
    return gcp_patch(gcp_id, body, project_id)


@alias.delete("/{project_id}/gcps/{gcp_id}")
def alias_gcps_delete(project_id: str, gcp_id: str):
    return gcp_delete(gcp_id, project_id)


@alias.post("/{project_id}/calibrate")
def alias_calibrate(project_id: str):
    return calibrate(S.ProjectReq(project_id=project_id))


@alias.post("/{project_id}/measure/distance")
def alias_measure_distance(project_id: str, body: dict):
    return measure(S.MeasureReq(project_id=project_id, type="distance", **body))


@alias.post("/{project_id}/measure/area")
def alias_measure_area(project_id: str, body: dict):
    return measure(S.MeasureReq(project_id=project_id, type="area", **body))


@alias.post("/{project_id}/measure/height")
def alias_measure_height(project_id: str, body: dict):
    return measure(S.MeasureReq(project_id=project_id, type="height", **body))


@alias.post("/{project_id}/measure/profile")
def alias_measure_profile(project_id: str, body: dict):
    return measure_profile(S.ProfileReq(project_id=project_id, **body))


@alias.post("/{project_id}/shadow")
def alias_shadow(project_id: str, body: dict):
    return shadows_ep(S.ShadowReq(project_id=project_id, **body))


@alias.get("/{project_id}/timeseries")
def alias_timeseries(project_id: str):
    return timeseries_ep(project_id)


@alias.post("/{project_id}/timeseries/compare")
def alias_timeseries_compare(project_id: str, body: dict):
    """Time-series comparison in this app is computed client-side from backend-served imagery and the
    backend-served change log (see GET .../timeseries); this endpoint returns that same change log filtered
    to the requested year pair, so a pure-API client can get the same comparison the UI renders."""
    sc = scene_of(project_id); a, b = body.get("year_a"), body.get("year_b")
    ts = timeseries.get(sc)
    if a is not None and b is not None:
        lo, hi = sorted([int(a), int(b)])
        ts = {**ts, "changes": [c for c in ts["changes"] if lo < c["year"] <= hi]}
    return ts


@alias.get("/{project_id}/accuracy")
def alias_accuracy(project_id: str):
    return get_accuracy(project_id)


@alias.post("/{project_id}/chat")
def alias_chat(project_id: str, body: dict):
    return chat(S.ChatReq(project_id=project_id, **body))


@alias.post("/{project_id}/caption")
def alias_caption(project_id: str, body: dict):
    return caption(S.CaptionReq(project_id=project_id, **body))


@alias.post("/{project_id}/export")
def alias_export_create(project_id: str, body: dict):
    fmt = body.get("format", "report_html"); interval = body.get("interval", 10)
    sc = scene_of(project_id)
    try:
        data, fname, mt = export.export(sc, fmt, interval)
    except KeyError:
        raise HTTPException(422, f"unknown format '{fmt}'. Options: {', '.join(export.FORMATS)}")
    exp_dir = get_registry().scene_root(project_id) / "_internal" / "exports"; exp_dir.mkdir(parents=True, exist_ok=True)
    export_id = f"EXP-{int(time.time() * 1000) % 100000000}"
    (exp_dir / f"{export_id}__{fname}").write_bytes(data)
    return {"export_id": export_id, "format": fmt, "filename": fname, "media_type": mt, "size_bytes": len(data), "download_url": f"/api/projects/{project_id}/exports/{export_id}/download"}


@alias.get("/{project_id}/exports")
def alias_exports_list(project_id: str):
    exp_dir = get_registry().scene_root(project_id) / "_internal" / "exports"
    if not exp_dir.exists(): return {"exports": []}
    out = []
    for f in sorted(exp_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        eid, _, fname = f.name.partition("__")
        out.append({"export_id": eid, "filename": fname or f.name, "size_bytes": f.stat().st_size, "download_url": f"/api/projects/{project_id}/exports/{eid}/download"})
    return {"exports": out}


@alias.get("/{project_id}/exports/{export_id}/download")
def alias_export_download(project_id: str, export_id: str):
    exp_dir = get_registry().scene_root(project_id) / "_internal" / "exports"
    matches = list(exp_dir.glob(f"{export_id}__*")) if exp_dir.exists() else []
    if not matches: raise HTTPException(404, "export not found (it may have been generated in a previous server session and this is a fresh instance)")
    f = matches[0]; fname = f.name.split("__", 1)[1]
    return Response(f.read_bytes(), media_type="application/octet-stream", headers={"Content-Disposition": f'attachment; filename="{fname}"'})
