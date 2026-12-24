"""System endpoints + project lifecycle (spec section 33 / 34 Test 1, Test 2)."""
from __future__ import annotations


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["demo_ready"] is True
    assert "config" in body


def test_capabilities(client):
    r = client.get("/api/capabilities")
    assert r.status_code == 200
    body = r.json()
    assert body["gpu_required"] is False
    assert body["paid_api_required"] is False
    assert "depth_estimation" in body and "assistant" in body and "news" in body


def test_list_projects_includes_demo(client, demo_ready):
    r = client.get("/api/projects")
    assert r.status_code == 200
    ids = [p["id"] for p in r.json()["projects"]]
    assert "demo" in ids


def test_create_project_via_alias(client):
    r = client.post("/api/projects", json={"name": "pytest project"})
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "pytest project"
    assert body["status"] == "empty"
    pid = body["id"]
    # retrievable afterwards
    r2 = client.get(f"/api/projects/{pid}")
    assert r2.status_code == 200
    assert r2.json()["id"] == pid


def test_get_unknown_project_404(client):
    r = client.get("/api/project/does-not-exist")
    assert r.status_code == 404


def test_demo_project_metadata_via_api(client, demo_ready):
    """Test 2 (demo project): metadata must be retrieved through an API, not hardcoded in the frontend."""
    scene = demo_ready["scene"]
    assert scene["name"] == "Nandipur Test Region"
    assert scene["is_synthetic"] is True
    assert scene["counts"]["buildings"] == 28
    assert scene["calibration"]["status"] in ("calibrated", "calibrated_few_gcps")


def test_demo_delete_is_refused(client):
    r = client.delete("/api/project/demo")
    assert r.status_code == 409
