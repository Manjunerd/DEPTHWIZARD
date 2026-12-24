"""DepthWizard prototype API.  Run:  uvicorn app.main:app --reload --port 8000  (from backend/)"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.routes import alias, router
from .config import settings
from .services.scene_store import get_registry


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_registry().get_scene("demo")  # generates the demo package on first start, warms the scene
    yield


app = FastAPI(title="DepthWizard API (prototype)", version="0.1.0", description="Single-view height estimation, terrain reconstruction and 3D geospatial intelligence. Runs on synthetic demo data.", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"], expose_headers=["Content-Disposition", "X-Grid-Width", "X-Grid-Height"])
app.include_router(router)
app.include_router(alias)  # /api/projects/{project_id}/... spec-contract aliases, see api/routes.py


@app.get("/")
def root():
    return {"name": "DepthWizard API", "docs": "/docs", "health": "/api/health"}
