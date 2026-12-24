"""Depth-estimation interface.

`DepthEstimator.estimate()` is the seam where a monocular network plugs in. Two implementations ship:

* `ModelDepthEstimator` - a *pretrained* depth network (default: Depth Anything V2 Small, via Hugging Face
  `transformers`). This is what produces a genuine scene-aware surface from a photo. It needs `torch` +
  `transformers` (see requirements-model.txt) and a one-time weight download, so it is opt-in
  (`DEPTH_BACKEND=model`). If it cannot run it FAILS LOUDLY with an actionable message - it never silently
  substitutes the heuristic, because a brightness map presented as a reconstruction is worse than an error.
* `HeuristicEstimator` - a brightness/texture proxy. It is NOT a depth model: bright pixels simply become "high"
  (so a sky becomes a cliff). It exists so the pipeline is runnable with zero downloads; treat its output as a
  placeholder only.

What the numbers mean: both return a *relative* surface (higher = taller/closer). Metres only appear after
GCP calibration. A monocular model also cannot know absolute scale, and on a non-nadir (oblique / street-level)
photo "closer to the camera" is a camera-space relief, not height above a map plane.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
from scipy import ndimage

from ..config import settings
from .scene_store import PRIOR_AB


@dataclass
class DepthResult:
    depth: np.ndarray      # 0..1 relative depth/height, (grid_n, grid_n); higher = taller / closer to the camera
    rel_dsm: np.ndarray    # relative surface height in model units (metric = a*rel + b after calibration)
    rel_dem: np.ndarray    # relative bare-earth estimate
    confidence: np.ndarray  # 0..1 - an edge-proximity PROXY, not an uncertainty reported by the model


class DepthModelUnavailable(RuntimeError):
    """The configured depth model cannot run. The message is shown to the user, so it must say what to do."""


class DepthEstimator:
    name = "base"
    is_real_model = False
    mode_label = "base"

    def estimate(self, rgb: np.ndarray, grid_n: int) -> DepthResult:  # rgb: uint8 (H, W, 3)
        raise NotImplementedError


def _package(d: np.ndarray) -> DepthResult:
    """Shared tail: 0..1 relative depth -> relative DSM/DEM + edge-based confidence proxy."""
    d = np.clip(d, 0, 1).astype(np.float32)
    a, b = PRIOR_AB
    to_rel = lambda x: (120 + 150 * x - b) / a  # spread over ~120-270 m under the assumed prior scale
    dsm = to_rel(d)
    dem = to_rel(ndimage.gaussian_filter(ndimage.grey_opening(d, size=(7, 7)), 3.0))
    edge = np.clip(np.hypot(*np.gradient(ndimage.gaussian_filter(d, 1.0))) * 40, 0, 1)
    conf = np.clip(0.78 - 0.30 * edge, 0.35, 0.8)
    return DepthResult(d, dsm.astype(np.float32), dem.astype(np.float32), conf.astype(np.float32))


class HeuristicEstimator(DepthEstimator):
    """NOT a trained model: brightness/texture heuristic so any upload yields *something*. Placeholder only."""
    name = "heuristic-luminance (placeholder, not a depth model)"
    mode_label = "heuristic"

    def estimate(self, rgb, grid_n):
        from PIL import Image

        small = np.asarray(Image.fromarray(rgb).resize((grid_n, grid_n), Image.BILINEAR), dtype=np.float32) / 255.0
        lum = 0.299 * small[..., 0] + 0.587 * small[..., 1] + 0.114 * small[..., 2]

        # Check for sky at top: very high brightness and low local variance
        top_lum = lum[:int(grid_n * 0.25)]
        local_std = ndimage.generic_filter(lum, np.std, size=5)
        sky_like = (lum > 0.65) & (local_std < 0.06)
        is_perspective_sky = float(sky_like[:int(grid_n * 0.20)].mean()) > 0.15

        if is_perspective_sky:
            lab, _ = ndimage.label(sky_like)
            sky_labels = np.unique(lab[0])
            top_sky = np.isin(lab, sky_labels[sky_labels > 0])
            horizon_row = np.zeros(grid_n, dtype=int)
            for c in range(grid_n):
                sr = np.where(top_sky[:, c])[0]
                horizon_row[c] = sr[-1] if len(sr) > 0 else 0
            v_peak = max(int(horizon_row.min()), 0)
            rows = np.arange(grid_n)[:, None]
            denom = max(grid_n - 1 - v_peak, 1)
            vertical_rise = np.clip((grid_n - 1 - rows) / denom, 0.0, 1.0)
            shading = ndimage.gaussian_filter(lum, 3) - ndimage.gaussian_filter(lum, 15)
            h = np.clip(vertical_rise ** 1.8 + 0.2 * shading, 0.0, 1.0)
            for c in range(grid_n):
                hr = horizon_row[c]
                if hr > 0:
                    h[:hr, c] = h[hr, c] * np.linspace(0.95, 1.0, hr)
            return _package(h)

        norm = lambda a: (a - np.percentile(a, 2)) / (np.percentile(a, 98) - np.percentile(a, 2) + 1e-6)
        d = np.clip(0.55 * norm(ndimage.gaussian_filter(lum, 5)) + 0.45 * norm(ndimage.gaussian_filter(lum, 22)), 0, 1)
        green = np.clip(small[..., 1] - 0.5 * (small[..., 0] + small[..., 2]), 0, 1)
        return _package(np.clip(d + 0.10 * ndimage.gaussian_filter(green, 3), 0, 1))


class ModelDepthEstimator(DepthEstimator):
    """Pretrained monocular depth network via transformers' `depth-estimation` pipeline."""
    is_real_model = True
    mode_label = "model"
    _cache: dict = {}  # (model_id, device) -> pipeline; loading is slow, so do it once per process

    def __init__(self, model_id: str | None = None, device: str | None = None, pipeline_factory: Callable | None = None):
        self.model_id = model_id or settings.depth_model_id
        self.device = device or settings.depth_device
        self._factory = pipeline_factory  # injectable so tests can exercise everything except the real weights
        self.name = f"{self.model_id} (pretrained monocular depth)"

    def _load(self):
        import os
        key = (self.model_id, self.device)
        if self._factory is None and key in ModelDepthEstimator._cache:
            return ModelDepthEstimator._cache[key]
        factory = self._factory
        if factory is None:
            try:
                from transformers import pipeline as factory  # type: ignore
            except ImportError as e:
                raise DepthModelUnavailable(
                    "DEPTH_BACKEND=model needs the `torch` and `transformers` packages, which are not installed. "
                    "Run `pip install -r requirements-model.txt` in the backend folder (for a CPU-only torch use "
                    "`pip install torch --index-url https://download.pytorch.org/whl/cpu`), then restart the backend. "
                    "Or set DEPTH_BACKEND=heuristic to use the brightness placeholder instead."
                ) from e
        pipe = None
        orig_hf = os.environ.get("HF_HUB_OFFLINE")
        orig_tf = os.environ.get("TRANSFORMERS_OFFLINE")
        # Try local cached weights first to avoid network checks and retry timeouts
        try:
            os.environ["HF_HUB_OFFLINE"] = "1"
            os.environ["TRANSFORMERS_OFFLINE"] = "1"
            pipe = factory(task="depth-estimation", model=self.model_id, device=self.device)
        except Exception:
            if orig_hf is None: os.environ.pop("HF_HUB_OFFLINE", None)
            else: os.environ["HF_HUB_OFFLINE"] = orig_hf
            if orig_tf is None: os.environ.pop("TRANSFORMERS_OFFLINE", None)
            else: os.environ["TRANSFORMERS_OFFLINE"] = orig_tf
            try:
                pipe = factory(task="depth-estimation", model=self.model_id, device=self.device)
            except Exception as e:
                raise DepthModelUnavailable(
                    f"Could not load depth model '{self.model_id}' ({type(e).__name__}: {e}). The first run downloads the weights "
                    "from huggingface.co, so it needs internet access once; afterwards they are cached locally. Check the "
                    "model id (DEPTH_MODEL_ID) and your connection, or set DEPTH_BACKEND=heuristic."
                ) from e
        finally:
            if orig_hf is None: os.environ.pop("HF_HUB_OFFLINE", None)
            else: os.environ["HF_HUB_OFFLINE"] = orig_hf
            if orig_tf is None: os.environ.pop("TRANSFORMERS_OFFLINE", None)
            else: os.environ["TRANSFORMERS_OFFLINE"] = orig_tf

        if self._factory is None and pipe is not None:
            ModelDepthEstimator._cache[key] = pipe
        return pipe

    def estimate(self, rgb, grid_n):
        from PIL import Image

        pipe = self._load()
        out = pipe(Image.fromarray(rgb))
        pd = out["predicted_depth"]
        if hasattr(pd, "detach"):
            pd = pd.detach().cpu().numpy()
        raw = np.squeeze(np.asarray(pd, dtype=np.float32))
        if raw.ndim != 2 or not np.isfinite(raw).all():
            raise DepthModelUnavailable(f"Depth model '{self.model_id}' returned an unexpected output (shape {raw.shape}); expected a 2-D finite depth map.")
        raw = np.asarray(Image.fromarray(raw).resize((grid_n, grid_n), Image.BILINEAR), dtype=np.float32)

        # Detect sky in perspective landscape photos
        p95 = np.percentile(raw, 95)
        sky_mask = raw < 0.08 * p95
        is_perspective_sky = float(sky_mask[:int(grid_n * 0.20)].mean()) > 0.12

        if is_perspective_sky:
            lab, _ = ndimage.label(sky_mask)
            sky_labels = np.unique(lab[0])
            top_sky = np.isin(lab, sky_labels[sky_labels > 0])

            horizon_row = np.zeros(grid_n, dtype=int)
            for c in range(grid_n):
                sky_rows = np.where(top_sky[:, c])[0]
                horizon_row[c] = sky_rows[-1] if len(sky_rows) > 0 else 0
            v_peak = max(int(horizon_row.min()), 0)

            rows = np.arange(grid_n)[:, None]
            land_mask = ~top_sky

            denom = max(grid_n - 1 - v_peak, 1)
            vertical_rise = np.clip((grid_n - 1 - rows) / denom, 0.0, 1.0)

            raw_smooth = ndimage.gaussian_filter(raw, sigma=15)
            local_relief = np.clip((raw_smooth - raw) / (raw_smooth + 1e-4), -0.5, 1.0)

            height_land = vertical_rise ** 1.8 + 0.3 * local_relief
            h_min, h_max = np.percentile(height_land[land_mask], [1, 99])
            norm_land = np.clip((height_land - h_min) / (h_max - h_min + 1e-6), 0.0, 1.0)

            norm_surface = norm_land.copy()
            for c in range(grid_n):
                hr = horizon_row[c]
                if hr > 0:
                    fade = np.linspace(0.95, 1.0, hr)
                    norm_surface[:hr, c] = norm_surface[hr, c] * fade
            return _package(norm_surface)

        lo, hi = np.percentile(raw, [2, 98])
        # Depth Anything returns relative INVERSE depth: larger = closer to the camera = "higher" in a surface model.
        return _package((raw - lo) / (hi - lo + 1e-6))


def get_estimator(name: str | None = None, **kw) -> DepthEstimator:
    n = (name or settings.depth_backend).lower()
    return ModelDepthEstimator(**kw) if n in ("model", "torch") else HeuristicEstimator()
