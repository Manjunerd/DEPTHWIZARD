from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class ProcessReq(BaseModel):
    project_id: str = "demo"
    mode: str = "demo_replay"


class ProjectReq(BaseModel):
    project_id: str = "demo"


class GcpReq(BaseModel):
    project_id: str = "demo"
    elevation: float
    lat: Optional[float] = None
    lon: Optional[float] = None
    x: Optional[float] = None
    y: Optional[float] = None
    px: Optional[float] = None
    py: Optional[float] = None
    label: Optional[str] = None


class GcpPatch(BaseModel):
    enabled: bool


class MeasureReq(BaseModel):
    project_id: str = "demo"
    type: str = Field(..., description="point | distance | area | height")
    points_xy: Optional[list[list[float]]] = None
    points_lonlat: Optional[list[list[float]]] = None
    label: Optional[str] = None
    save: bool = True


class ShadowReq(BaseModel):
    project_id: str = "demo"
    date: str = "2026-03-21"
    time: Optional[str] = None
    utc_offset: Optional[float] = None


class ChatReq(BaseModel):
    project_id: str = "demo"
    message: str
    context: Optional[dict[str, Any]] = None


class CaptionReq(BaseModel):
    project_id: str = "demo"
    query: str = "Describe this scene"
    point: Optional[dict[str, float]] = None
    building_id: Optional[str] = None


class GamusLoadReq(BaseModel):
    sample_id: str


class CreateProjectReq(BaseModel):
    name: Optional[str] = None


class ProfileReq(BaseModel):
    project_id: str = "demo"
    points_xy: Optional[list[list[float]]] = None
    points_lonlat: Optional[list[list[float]]] = None
    samples: int = Field(100, ge=2, le=2000)
    save: bool = True
    label: Optional[str] = None
