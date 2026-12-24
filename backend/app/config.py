"""Runtime configuration (environment driven). See .env.example at the project root."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_ROOT.parent
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(BACKEND_ROOT / ".env")


def _bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    return default if v is None else v.strip().lower() in {"1", "true", "yes", "on"}


def _depth_backend() -> str:
    v = os.getenv("DEPTH_BACKEND", "heuristic").strip().lower()
    return "model" if v in ("model", "torch") else "heuristic"  # "torch" kept as an alias of "model"


class Settings:
    demo_dir: Path = Path(os.getenv("DEMO_DIR", PROJECT_ROOT / "demo")).resolve()
    data_dir: Path = Path(os.getenv("DATA_DIR", BACKEND_ROOT / "app" / "data")).resolve()
    cors_origins: list[str] = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]
    demo_mode: bool = _bool("DEMO_MODE", True)
    # Pipeline
    pipeline_step_delay: float = float(os.getenv("PIPELINE_STEP_DELAY", "0.65"))
    depth_backend: str = _depth_backend()  # heuristic (brightness proxy, NOT a reconstruction) | model (pretrained depth network)
    depth_model_id: str = os.getenv("DEPTH_MODEL_ID", "depth-anything/Depth-Anything-V2-Small-hf")  # Apache-2.0 (Small only; Base/Large are CC-BY-NC)
    depth_device: str = os.getenv("DEPTH_DEVICE", "cpu")
    # Upload limits (SECURITY.md / spec section 31)
    max_upload_mb: float = float(os.getenv("MAX_UPLOAD_MB", "40"))
    max_image_px: int = int(os.getenv("MAX_IMAGE_PX", "8000"))
    # News provider: local (demo json) | api (stub, needs NEWS_API_KEY)
    news_provider: str = os.getenv("NEWS_PROVIDER", "local")
    news_api_url: str = os.getenv("NEWS_API_URL", "")
    news_api_key: str = os.getenv("NEWS_API_KEY", "")
    # Assistant: rule (deterministic, local) | llm (stub hook)
    assistant_backend: str = os.getenv("ASSISTANT_BACKEND", "rule")
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    # GAMUS adapter (https://huggingface.co/datasets/earthflow/GAMUS)
    # Confirmed real layout (inspected on Hugging Face, Oct 2026): top-level images/, heights/, classes/,
    # each split into train/ val/ test/. Height files are per-tile HDF5 (*_AGL.h5, above-ground-level metres).
    # CC-BY-4.0. ~5,900 tiles total (1.2k/1.6k/3.1k train/val/test), ~80 GB. No camera/calibration metadata,
    # no absolute elevation datum and no building polygons are shipped with it -- see gamus.py docstring.
    gamus_dir: str = os.getenv("GAMUS_DIR", "")
    gamus_split: str = os.getenv("GAMUS_SPLIT", "val")
    gamus_images_subdir: str = os.getenv("GAMUS_IMAGES_SUBDIR", "images")
    gamus_heights_subdir: str = os.getenv("GAMUS_HEIGHTS_SUBDIR", "heights")
    gamus_classes_subdir: str = os.getenv("GAMUS_CLASSES_SUBDIR", "classes")
    gamus_height_dataset_key: str = os.getenv("GAMUS_HEIGHT_DATASET_KEY", "")  # HDF5 dataset key inside each .h5; "" = auto-detect
    gamus_gsd_m: float = float(os.getenv("GAMUS_GSD_M", "0.5"))  # GAMUS tiles are sub-metre aerial GSD; verify per-tile if exact value matters
    gamus_height_is_agl: bool = _bool("GAMUS_HEIGHT_IS_AGL", True)  # GAMUS heights are above-ground-level (nDSM-like), not absolute elevation


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
