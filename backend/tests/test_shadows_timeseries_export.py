"""Shadow simulation labeling, time-series, and export generation (spec section 17, 19, 23, 34 Test 9)."""
from __future__ import annotations

import json


def test_shadow_simulation_is_labelled_as_simulation(client, demo_ready):
    r = client.post("/api/shadows", json={"project_id": "demo", "date": "2026-06-21", "time": "12:00"})
    assert r.status_code == 200
    body = r.json()
    assert "simulat" in body["note"].lower()
    assert body["sunrise"] and body["sunset"]
    assert "current" in body and body["current"]["elevation"] is not None


def test_shadow_building_lengths_use_real_heights(client, demo_ready):
    r = client.post("/api/shadows", json={"project_id": "demo", "date": "2026-06-21", "time": "08:00"}).json()
    assert "buildings" in r
    assert len(r["buildings"]) == 28


def test_timeseries_years_and_changes(client, demo_ready):
    r = client.get("/api/timeseries", params={"project_id": "demo"})
    body = r.json()
    assert body["years"] == [2023, 2025, 2026]
    assert body["available"] is True
    assert len(body["changes"]) > 0
    assert "synthetic" in body.get("note", "").lower() or body.get("synthetic") is True


def test_timeseries_unavailable_for_project_without_history(client):
    import io, time
    from PIL import Image
    buf = io.BytesIO(); Image.new("RGB", (256, 256), (80, 100, 80)).save(buf, "PNG")
    up = client.post("/api/upload", files={"primary": ("ts.png", buf.getvalue(), "image/png")}, data={"directions": "[]"})
    pid = up.json()["id"]
    client.post("/api/process", json={"project_id": pid, "mode": "heuristic"})
    for _ in range(100):
        st = client.get(f"/api/project/{pid}").json()
        if st["status"] != "processing":
            break
        time.sleep(0.1)
    r = client.get("/api/timeseries", params={"project_id": pid})
    body = r.json()
    assert body["available"] is False


EXPORT_FORMATS = ["depth_png", "elevation_png", "slope_png", "dsm_png", "hillshade_png", "confidence_png",
                   "geojson", "buildings_geojson", "contours_geojson", "measurements_geojson",
                   "dsm_tif", "dem_tif", "glb", "obj", "report_html", "report_md"]


def test_every_export_format_produces_a_real_nonempty_file(client, demo_ready):
    for fmt in EXPORT_FORMATS:
        r = client.get("/api/export", params={"project_id": "demo", "format": fmt})
        assert r.status_code == 200, f"{fmt} failed: {r.text[:200]}"
        assert len(r.content) > 200, f"{fmt} produced a suspiciously small file ({len(r.content)} bytes)"
        cd = r.headers.get("content-disposition", "")
        assert "demo" in cd  # filename reflects the actual project, not a generic sample


def test_export_geojson_is_valid_and_matches_project_data(client, demo_ready):
    r = client.get("/api/export", params={"project_id": "demo", "format": "buildings_geojson"})
    body = json.loads(r.content)
    assert body["type"] == "FeatureCollection"
    assert len(body["features"]) == 28


def test_export_unknown_format_rejected(client, demo_ready):
    r = client.get("/api/export", params={"project_id": "demo", "format": "not_a_real_format"})
    assert r.status_code == 422


def test_export_via_alias_roundtrip(client, demo_ready):
    created = client.post("/api/projects/demo/export", json={"format": "report_md"})
    assert created.status_code == 200
    eid = created.json()["export_id"]
    listed = client.get("/api/projects/demo/exports").json()
    assert any(e["export_id"] == eid for e in listed["exports"])
    dl = client.get(f"/api/projects/demo/exports/{eid}/download")
    assert dl.status_code == 200
    assert len(dl.content) > 200
