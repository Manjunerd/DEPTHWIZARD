"""AI assistant/caption fallback honesty, news labeling, and accuracy dashboard (spec section 14, 20-22, 34 Test 7/8)."""
from __future__ import annotations


def test_chat_answers_are_grounded_not_fabricated(client, demo_ready):
    r = client.post("/api/chat", json={"project_id": "demo", "message": "What is the highest point?"})
    assert r.status_code == 200
    body = r.json()
    assert "highest" in body["answer"].lower()
    assert body["generated_by"]  # must disclose which backend answered (fallback indicator)
    assert "rule" in body["generated_by"].lower() or "local" in body["generated_by"].lower()


def test_chat_tallest_building_matches_actual_data(client, demo_ready):
    buildings = client.get("/api/buildings", params={"project_id": "demo"}).json()
    tallest_id = buildings["summary"]["tallest"]
    r = client.post("/api/chat", json={"project_id": "demo", "message": "Which building is tallest?"})
    assert tallest_id in r.json()["answer"]


def test_chat_specific_building_height_matches_backend_value(client, demo_ready):
    b = client.get("/api/projects/demo/buildings/B-014").json()
    r = client.post("/api/chat", json={"project_id": "demo", "message": "What is the height of building B-014?"})
    answer = r.json()["answer"]
    assert "B-014" in answer
    assert f"{b['height']:.1f}" in answer  # the number must come from the real building record, not be invented


def test_chat_handles_unknown_scene_gracefully(client):
    r = client.post("/api/chat", json={"project_id": "no-such-project", "message": "hello"})
    assert r.status_code in (404, 409)


def test_caption_is_labelled_demo_and_grounded(client, demo_ready):
    r = client.post("/api/caption", json={"project_id": "demo", "query": "Describe the buildings"})
    assert r.status_code == 200
    body = r.json()
    assert body["ai_generated"] is True
    assert "demo" in body["label"].lower() or "rule" in body["label"].lower()
    assert "28" in body["caption"]  # real building count, not a canned string


def test_news_is_labelled_demo_not_live(client, demo_ready):
    r = client.get("/api/news", params={"project_id": "demo"})
    assert r.status_code == 200
    body = r.json()
    assert body["demo"] is True
    assert "demo" in body["feed"].lower()
    assert len(body["articles"]) > 0
    for a in body["articles"][:3]:
        assert a.get("demo") is True


def test_news_category_filter(client, demo_ready):
    r = client.get("/api/news", params={"project_id": "demo", "category": "Disaster"})
    body = r.json()
    assert all(a["category"] == "Disaster" for a in body["articles"])


def test_accuracy_available_for_demo_with_disclaimer(client, demo_ready):
    r = client.get("/api/accuracy", params={"project_id": "demo"})
    body = r.json()
    assert body["available"] is True
    assert "synthetic" in body["disclaimer"].lower()
    assert body["summary"]["mae_m"] >= 0


def test_accuracy_unavailable_for_project_without_reference(client):
    import io, time
    from PIL import Image
    buf = io.BytesIO(); Image.new("RGB", (256, 256), (80, 100, 80)).save(buf, "PNG")
    up = client.post("/api/upload", files={"primary": ("acc.png", buf.getvalue(), "image/png")}, data={"directions": "[]"})
    pid = up.json()["id"]
    client.post("/api/process", json={"project_id": pid, "mode": "heuristic"})
    for _ in range(100):
        st = client.get(f"/api/project/{pid}").json()
        if st["status"] != "processing":
            break
        time.sleep(0.1)
    r = client.get("/api/accuracy", params={"project_id": pid})
    body = r.json()
    assert body["available"] is False
    assert "not" in body["message"].lower()  # must explain, not fabricate a score
