"""Upload validation + processing pipeline (spec section 7, 8, 34 Test 1/2)."""
from __future__ import annotations

import io
import time

from PIL import Image


def _png_bytes(size=(300, 220), color=(90, 120, 90)):
    im = Image.new("RGB", size, color)
    buf = io.BytesIO(); im.save(buf, "PNG")
    return buf.getvalue()


def test_upload_rejects_bad_extension(client):
    r = client.post("/api/upload", files={"primary": ("note.txt", b"not an image", "text/plain")}, data={"directions": "[]"})
    assert r.status_code == 422


def test_upload_rejects_corrupt_image(client):
    r = client.post("/api/upload", files={"primary": ("broken.png", b"\x89PNG not actually valid data", "image/png")}, data={"directions": "[]"})
    assert r.status_code == 422


def test_upload_accepts_valid_png_and_reports_metadata(client):
    r = client.post("/api/upload", files={"primary": ("scene.png", _png_bytes(), "image/png")}, data={"directions": "[]", "name": "pytest upload"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "uploaded"
    f = body["files"][0]
    assert f["width"] == 300 and f["height"] == 220
    assert f["format"] == "PNG"
    assert f["bounds"] is None  # a plain PNG has no georeference -- must not be fabricated


def test_process_requires_uploaded_files(client):
    r = client.post("/api/projects", json={"name": "empty project"})
    pid = r.json()["id"]
    r2 = client.post("/api/process", json={"project_id": pid, "mode": "heuristic"})
    assert r2.status_code == 422


def test_full_heuristic_pipeline_reaches_ready(client):
    up = client.post("/api/upload", files={"primary": ("scene2.png", _png_bytes((256, 256)), "image/png")}, data={"directions": "[]"})
    pid = up.json()["id"]
    started = client.post("/api/process", json={"project_id": pid, "mode": "heuristic"})
    assert started.status_code == 200
    for _ in range(100):
        st = client.get(f"/api/project/{pid}").json()
        if st["status"] != "processing":
            break
        time.sleep(0.1)
    assert st["status"] == "ready", st.get("error")
    pipe = st["pipeline"]
    assert pipe["state"] == "done"
    assert all(s["state"] == "done" for s in pipe["stages"])
    scene = st["scene"]
    assert scene["processing"]["trained_model"] is False  # heuristic must never claim to be a trained model
    assert scene["calibration"]["status"] == "uncalibrated"  # no GCPs yet -> must not claim calibrated accuracy


def test_demo_replay_mode(client):
    up = client.post("/api/upload", files={"primary": ("scene3.png", _png_bytes(), "image/png")}, data={"directions": "[]"})
    pid = up.json()["id"]
    client.post("/api/process", json={"project_id": pid, "mode": "demo_replay"})
    for _ in range(100):
        st = client.get(f"/api/project/{pid}").json()
        if st["status"] != "processing":
            break
        time.sleep(0.1)
    assert st["status"] == "ready"
    assert any("demo" in w.lower() for w in st["scene"]["warnings"])
