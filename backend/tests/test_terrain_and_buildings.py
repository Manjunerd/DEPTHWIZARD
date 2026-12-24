"""Depth/DSM/slope/contour/building queries against the demo scene (spec section 9-12, 34 Test 3/4/5)."""
from __future__ import annotations


def test_depth_endpoint_labels_as_relative(client, demo_ready):
    r = client.post("/api/depth", json={"project_id": "demo"})
    assert r.status_code == 200
    body = r.json()
    assert "relative" in body["note"].lower()


def test_dsm_endpoint(client, demo_ready):
    r = client.post("/api/dsm", json={"project_id": "demo"})
    assert r.status_code == 200
    body = r.json()
    assert body["dsm"]["max"] > body["dsm"]["min"]
    assert body["calibration_status"] in ("calibrated", "calibrated_few_gcps")


def test_slope_point_query(client, demo_ready):
    r = client.get("/api/slope", params={"project_id": "demo", "x": 900, "y": 900})
    assert r.status_code == 200
    pt = r.json()["point"]
    assert pt["slope_deg"] >= 0
    assert "elevation" in pt and "landcover" in pt


def test_slope_point_out_of_bounds_rejected(client, demo_ready):
    r = client.get("/api/slope", params={"project_id": "demo", "x": -500, "y": 50})
    assert r.status_code == 422


def test_contours_interval_changes_count(client, demo_ready):
    c5 = client.get("/api/contours", params={"project_id": "demo", "interval": 5}).json()
    c20 = client.get("/api/contours", params={"project_id": "demo", "interval": 20}).json()
    assert c5["count"] > c20["count"]


def test_contours_geojson_format(client, demo_ready):
    r = client.get("/api/contours", params={"project_id": "demo", "interval": 10, "format": "geojson"})
    body = r.json()
    assert body["type"] == "FeatureCollection"
    assert len(body["features"]) > 0


def test_buildings_list_matches_count(client, demo_ready):
    r = client.get("/api/buildings", params={"project_id": "demo"})
    body = r.json()
    assert body["count"] == 28 == len(body["buildings"])
    assert body["summary"]["tallest"] is not None


def test_building_detail_has_required_fields(client, demo_ready):
    r = client.get("/api/projects/demo/buildings/B-014")
    assert r.status_code == 200
    b = r.json()
    for field in ("id", "footprint", "ground_elevation", "roof_elevation", "height", "confidence"):
        assert field in b


def test_building_not_found(client, demo_ready):
    r = client.get("/api/projects/demo/buildings/B-999")
    assert r.status_code == 404
