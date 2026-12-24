"""Depth-estimator seam: placeholder honesty, model-estimator plumbing (with a stub network), and loud failure.

NOTE: these tests deliberately do NOT download or run real model weights (CI/sandbox has no network for that). They prove the
code around the network is correct; they say nothing about the network's accuracy on any particular image.
"""
from __future__ import annotations

import io
import sys
import time

import numpy as np
import pytest
from PIL import Image

from app.config import settings
from app.services import depth as depth_mod
from app.services.depth import DepthModelUnavailable, HeuristicEstimator, ModelDepthEstimator


def _rgb(n=256):
    rng = np.random.default_rng(0)
    return (rng.random((n, n, 3)) * 255).astype(np.uint8)


def _stub_factory(depth_fn):
    """Mimics transformers.pipeline("depth-estimation") returning {"predicted_depth": tensor-like}."""
    def factory(task, model, device):
        assert task == "depth-estimation"
        return lambda img: {"predicted_depth": depth_fn(np.asarray(img))}
    return factory


def test_model_estimator_orients_near_as_high_and_normalises():
    # raw disparity: large (=close) at bottom-left, small (=far) top-right, at a *different* resolution than the grid
    yy, xx = np.mgrid[0:90, 0:120].astype(np.float32)
    raw = 5.0 + 40.0 * (yy / 90.0) * (1 - xx / 120.0)
    est = ModelDepthEstimator(model_id="stub/model", device="cpu", pipeline_factory=_stub_factory(lambda img: raw[None]))  # (1,H,W) like a tensor
    res = est.estimate(_rgb(), 64)
    assert res.depth.shape == res.rel_dsm.shape == res.rel_dem.shape == res.confidence.shape == (64, 64)
    assert 0.0 <= res.depth.min() and res.depth.max() <= 1.0 and res.depth.max() > 0.9
    assert res.depth[-4:, :4].mean() > res.depth[:4, -4:].mean() + 0.5   # bottom-left (close) is higher than top-right (far)
    assert np.corrcoef(res.depth.ravel(), res.rel_dsm.ravel())[0, 1] > 0.999  # DSM is a monotone function of depth
    assert est.is_real_model and "stub/model" in est.name


def test_model_estimator_rejects_garbage_output():
    est = ModelDepthEstimator(model_id="stub/model", pipeline_factory=_stub_factory(lambda img: np.full((8, 8), np.nan, np.float32)))
    with pytest.raises(DepthModelUnavailable, match="unexpected output"):
        est.estimate(_rgb(), 32)


def test_missing_transformers_gives_actionable_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "transformers", None)  # makes `import transformers` raise ImportError
    ModelDepthEstimator._cache.clear()
    with pytest.raises(DepthModelUnavailable) as e:
        ModelDepthEstimator(model_id="x/y").estimate(_rgb(), 32)
    msg = str(e.value)
    assert "requirements-model.txt" in msg and "DEPTH_BACKEND=heuristic" in msg


def test_model_load_failure_is_actionable_not_silent():
    def boom(task, model, device):
        raise OSError("offline")
    with pytest.raises(DepthModelUnavailable) as e:
        ModelDepthEstimator(model_id="x/y", pipeline_factory=boom).estimate(_rgb(), 32)
    assert "x/y" in str(e.value) and "internet" in str(e.value)


def test_get_estimator_selection(monkeypatch):
    monkeypatch.setattr(settings, "depth_backend", "heuristic")
    assert isinstance(depth_mod.get_estimator(), HeuristicEstimator)
    monkeypatch.setattr(settings, "depth_backend", "model")
    assert isinstance(depth_mod.get_estimator(), ModelDepthEstimator)


def test_heuristic_is_flagged_as_placeholder():
    est = HeuristicEstimator()
    assert est.is_real_model is False and "placeholder" in est.name.lower()


def _png(size=(256, 256)):
    buf = io.BytesIO(); Image.new("RGB", size, (120, 130, 140)).save(buf, "PNG"); return buf.getvalue()


def _wait(client, pid):
    for _ in range(150):
        st = client.get(f"/api/project/{pid}").json()
        if st["status"] != "processing":
            return st
        time.sleep(0.1)
    raise AssertionError("pipeline did not finish")


def test_upload_pipeline_with_placeholder_warns_loudly(client):
    pid = client.post("/api/upload", files={"primary": ("a.png", _png(), "image/png")}, data={"directions": "[]"}).json()["id"]
    client.post("/api/process", json={"project_id": pid, "mode": "estimate"})
    st = _wait(client, pid)
    assert st["status"] == "ready"
    assert any("PLACEHOLDER" in w for w in st["scene"]["warnings"])
    assert st["scene"]["processing"]["trained_model"] is False


def test_model_backend_failure_errors_and_never_falls_back_to_heuristic(client, monkeypatch):
    monkeypatch.setattr(settings, "depth_backend", "model")
    monkeypatch.setattr(ModelDepthEstimator, "_load", lambda self: (_ for _ in ()).throw(DepthModelUnavailable("weights unavailable: test")))
    pid = client.post("/api/upload", files={"primary": ("b.png", _png(), "image/png")}, data={"directions": "[]"}).json()["id"]
    client.post("/api/process", json={"project_id": pid, "mode": "estimate"})
    st = _wait(client, pid)
    assert st["status"] == "error"
    assert "weights unavailable" in (st.get("error") or "")
    assert "scene" not in st            # no silently-substituted heuristic surface
    assert any(s["state"] == "error" for s in st["pipeline"]["stages"])


def test_capabilities_reports_real_depth_state(client, monkeypatch):
    caps = client.get("/api/capabilities").json()["depth_estimation"]
    assert caps["backend"] == "heuristic" and caps["trained_model_active"] is False and "PLACEHOLDER" in caps["note"]
    monkeypatch.setattr(settings, "depth_backend", "model")
    caps = client.get("/api/capabilities").json()["depth_estimation"]
    assert caps["trained_model_active"] is True and caps["model_id"] == settings.depth_model_id
    assert set(caps["model_dependencies_installed"]) == {"torch", "transformers"}
