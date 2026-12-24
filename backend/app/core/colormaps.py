"""Small colormap toolkit (no matplotlib dependency)."""
from __future__ import annotations

import numpy as np

CMAPS: dict[str, list[tuple[float, str]]] = {
    "hypso": [(0.0, "#2f6f55"), (0.18, "#6f9c5e"), (0.36, "#c3c072"), (0.55, "#b48a52"), (0.75, "#8a6446"), (0.9, "#c9c2b6"), (1.0, "#f4f1ea")],
    "magma": [(0.0, "#000004"), (0.14, "#1c1044"), (0.29, "#51127c"), (0.43, "#822681"), (0.57, "#b73779"), (0.71, "#e75263"), (0.86, "#fc8961"), (1.0, "#fcfdbf")],
    "viridis": [(0.0, "#440154"), (0.14, "#482475"), (0.29, "#414487"), (0.43, "#2a788e"), (0.57, "#22a884"), (0.71, "#7ad151"), (0.86, "#bddf26"), (1.0, "#fde725")],
    "slope": [(0.0, "#3f8f5a"), (0.17, "#8cbf5a"), (0.33, "#e2d35a"), (0.5, "#e8a23e"), (0.75, "#d9602f"), (1.0, "#8f1d2c")],
    "dsm": [(0.0, "#1d2a38"), (0.3, "#3d6480"), (0.55, "#84a99c"), (0.78, "#d5c69a"), (1.0, "#f7f5f0")],
}


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


_LUT: dict[str, np.ndarray] = {}


def lut(name: str) -> np.ndarray:
    if name not in _LUT:
        stops = CMAPS[name]
        xs = np.array([s[0] for s in stops])
        cols = np.array([_rgb(s[1]) for s in stops], dtype=np.float32)
        t = np.linspace(0, 1, 256)
        _LUT[name] = np.stack([np.interp(t, xs, cols[:, i]) for i in range(3)], axis=1)
    return _LUT[name]


def apply(name: str, t: np.ndarray) -> np.ndarray:
    """t in [0,1] (any shape) -> float32 RGB array in 0..255 with shape (*t.shape, 3)."""
    l = lut(name)
    idx = np.clip(np.asarray(t, dtype=np.float32), 0, 1) * 255.0
    lo = np.floor(idx).astype(np.int32)
    hi = np.minimum(lo + 1, 255)
    f = (idx - lo)[..., None]
    return l[lo] * (1 - f) + l[hi] * f


def legend(name: str, vmin: float, vmax: float, unit: str, label: str, tick_labels: list[str] | None = None) -> dict:
    return {"label": label, "unit": unit, "min": float(vmin), "max": float(vmax), "stops": [[t, c] for t, c in CMAPS[name]], "ticks": tick_labels}
