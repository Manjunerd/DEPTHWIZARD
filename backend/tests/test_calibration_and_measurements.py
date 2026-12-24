"""GCPs, calibration, and coordinate-aware measurement tools (spec section 13, 15, 34 Test 5/6).

Uses a dedicated uploaded project (not 'demo') so these tests can freely add/remove GCPs and recalibrate
without disturbing the shared demo fixture other test modules rely on.
"""
from __future__ import annotations

import io
import time

from PIL import Image


def _new_ready_project(client, size=(256, 256)):
    buf = io.BytesIO(); Image.new("RGB", size, (100, 130, 100)).save(buf, "PNG")
    up = client.post("/api/upload", files={"primary": ("calib.png", buf.getvalue(), "image/png")}, data={"directions": "[]"})
    pid = up.json()["id"]
    client.post("/api/process", json={"project_id": pid, "mode": "heuristic"})
    for _ in range(100):
        st = client.get(f"/api/project/{pid}").json()
        if st["status"] != "processing":
            break
        time.sleep(0.1)
    assert st["status"] == "ready"
    return pid, st["scene"]


def test_calibration_uncalibrated_before_gcps(client):
    pid, scene = _new_ready_project(client)
    assert scene["calibration"]["status"] == "uncalibrated"
    assert scene["calibration"]["n_gcp"] == 0


def test_gcp_add_validate_reject_out_of_bounds(client):
    pid, scene = _new_ready_project(client)
    size_m = scene["size_m"]
    r = client.post("/api/gcp", json={"project_id": pid, "x": size_m + 500, "y": 10, "elevation": 100})
    assert r.status_code == 422


def test_gcp_lifecycle_and_calibration_diagnostics(client):
    pid, scene = _new_ready_project(client)
    size_m = scene["size_m"]
    pts = [(50, 50, 101), (size_m - 50, 50, 140), (50, size_m - 50, 150), (size_m - 50, size_m - 50, 190)]
    ids = []
    for x, y, el in pts:
        r = client.post("/api/gcp", json={"project_id": pid, "x": x, "y": y, "elevation": el})
        assert r.status_code == 200
        ids.append(r.json()["gcp"]["id"])

    # too few usable GCPs still reports a clear, honest status (not a fabricated calibration)
    cal = client.post("/api/calibrate", json={"project_id": pid}).json()["calibration"]
    assert cal["n_gcp"] == 4
    assert cal["status"] in ("calibrated", "calibrated_few_gcps", "poor_fit")
    assert "residuals" in cal and len(cal["residuals"]) == 4

    # disabling a GCP changes the fit and is reflected immediately
    client.patch(f"/api/gcp/{ids[0]}", params={"project_id": pid}, json={"enabled": False})
    cal2 = client.post("/api/calibrate", json={"project_id": pid}).json()["calibration"]
    assert cal2["n_gcp"] == 3

    # delete restores to the previous count once recalibrated
    client.delete(f"/api/gcp/{ids[1]}", params={"project_id": pid})
    r = client.get("/api/gcp", params={"project_id": pid})
    assert len(r.json()["gcps"]) == 3


def test_measure_point_distance_area_height(client, demo_ready):
    pt = client.post("/api/measure", json={"project_id": "demo", "type": "point", "points_xy": [[500, 500]], "save": False}).json()
    assert "elevation" in pt["result"]

    dist = client.post("/api/measure", json={"project_id": "demo", "type": "distance", "points_xy": [[100, 100], [400, 100]], "save": False}).json()
    assert abs(dist["result"]["distance_m"] - 300) < 1

    area = client.post("/api/measure", json={"project_id": "demo", "type": "area", "points_xy": [[0, 0], [200, 0], [200, 200], [0, 200]], "save": False}).json()
    assert abs(area["result"]["area_m2"] - 40000) < 10

    height = client.post("/api/measure", json={"project_id": "demo", "type": "height", "points_xy": [[1000, 1000], [1005, 1005]], "save": False}).json()
    assert "height_m" in height["result"]


def test_measure_rejects_insufficient_points(client, demo_ready):
    r = client.post("/api/measure", json={"project_id": "demo", "type": "area", "points_xy": [[0, 0], [1, 1]], "save": False})
    assert r.status_code == 422


def test_measure_profile_endpoint(client, demo_ready):
    r = client.post("/api/measure/profile", json={"project_id": "demo", "points_xy": [[100, 100], [1500, 1500]], "samples": 20, "save": False})
    assert r.status_code == 200
    body = r.json()["result"]
    assert body["samples"] == 20
    assert len(body["stations"]) == 20
    assert body["stations"][0]["distance_m"] == 0
    assert all("elevation" in s and "slope_deg" in s for s in body["stations"])


def test_measure_profile_via_alias_route(client, demo_ready):
    r = client.post("/api/projects/demo/measure/profile", json={"points_xy": [[200, 200], [1000, 1000]], "samples": 10, "save": False})
    assert r.status_code == 200
    assert r.json()["result"]["samples"] == 10


def test_saved_measurements_persist_and_delete(client, demo_ready):
    before = len(client.get("/api/measurements", params={"project_id": "demo"}).json()["measurements"])
    m = client.post("/api/measure", json={"project_id": "demo", "type": "point", "points_xy": [[600, 600]]}).json()
    after = client.get("/api/measurements", params={"project_id": "demo"}).json()["measurements"]
    assert len(after) == before + 1
    r = client.delete(f"/api/measurements/{m['id']}", params={"project_id": "demo"})
    assert r.status_code == 200
    assert len(client.get("/api/measurements", params={"project_id": "demo"}).json()["measurements"]) == before
