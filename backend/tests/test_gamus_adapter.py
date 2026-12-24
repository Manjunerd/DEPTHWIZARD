"""GAMUS dataset adapter: honest fallback, correct real-dataset layout, and no fabricated data (spec section 4, 25)."""
from __future__ import annotations


def test_datasets_endpoint_discloses_gamus_is_synthetic_fallback(client):
    r = client.get("/api/datasets")
    assert r.status_code == 200
    gamus = next(d for d in r.json()["datasets"] if d["id"] == "gamus")
    assert gamus["using_demo_sample"] is True  # GAMUS_DIR is not set in the test environment
    assert gamus["license"] == "CC-BY-4.0"
    assert "AGL" in gamus["expected_layout"]["heights"]
    assert "not_provided_by_dataset" in gamus and len(gamus["not_provided_by_dataset"]) > 0


def test_gamus_sample_tile_loads_into_a_real_project(client):
    r = client.get("/api/datasets")
    gamus = next(d for d in r.json()["datasets"] if d["id"] == "gamus")
    stem = gamus["samples"][0]
    loaded = client.post("/api/datasets/gamus/load", json={"sample_id": stem})
    assert loaded.status_code == 200
    pid = loaded.json()["id"]
    scene = client.get(f"/api/project/{pid}").json()["scene"]
    assert scene["is_synthetic"] is True
    assert scene["processing"]["trained_model"] is False
    warn_text = " ".join(scene["warnings"]).lower()
    assert "synthetic" in warn_text
    assert "not supplied by the dataset" in warn_text or "derived locally" in warn_text


def test_gamus_unknown_tile_404s_cleanly(client):
    r = client.post("/api/datasets/gamus/load", json={"sample_id": "NOT_A_REAL_TILE"})
    assert r.status_code == 404
