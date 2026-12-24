"""Shared pytest fixtures. Tests run against a real app instance (TestClient -> ASGI, no network), with a
disposable DATA_DIR so they never touch a developer's real project state."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

import pytest


@pytest.fixture(scope="session", autouse=True)
def _isolated_data_dir():
    """Point DATA_DIR at a throwaway directory for the whole test session, before app.config is imported anywhere."""
    import os
    tmp = Path(tempfile.mkdtemp(prefix="depthwizard_test_"))
    os.environ["DATA_DIR"] = str(tmp)
    os.environ["PIPELINE_STEP_DELAY"] = "0.02"  # keep pipeline tests fast
    yield tmp
    shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def demo_ready(client):
    """Ensure the demo scene is generated and warm before tests that depend on it run."""
    r = client.get("/api/project/demo")
    assert r.status_code == 200
    return r.json()
