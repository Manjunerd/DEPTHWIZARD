"""Raster helpers: sampling, slope/aspect, hillshade, polygon rasterisation."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage


def sample_xy(grid: np.ndarray, x, y, size_m: float, order: int = 1):
    """Bilinear sample of a north-up grid at local metres (x east, y north)."""
    n_r, n_c = grid.shape
    cell_x, cell_y = size_m / n_c, size_m / n_r
    col = np.asarray(x, dtype=np.float64) / cell_x - 0.5
    row = (size_m - np.asarray(y, dtype=np.float64)) / cell_y - 0.5
    out = ndimage.map_coordinates(grid, [np.atleast_1d(row), np.atleast_1d(col)], order=order, mode="nearest")
    return out if np.ndim(x) else float(out[0])


def gradients(dem: np.ndarray, cell: float):
    """(dz/dx east, dz/dy north)."""
    gy_rows, gx = np.gradient(dem, cell)
    return gx, -gy_rows


def slope_deg(dem: np.ndarray, cell: float) -> np.ndarray:
    gx, gy = gradients(dem, cell)
    return np.degrees(np.arctan(np.hypot(gx, gy)))


def aspect_deg(dem: np.ndarray, cell: float) -> np.ndarray:
    gx, gy = gradients(dem, cell)
    return (np.degrees(np.arctan2(-gx, -gy)) + 360.0) % 360.0


def hillshade(dem: np.ndarray, cell: float, az: float = 315.0, alt: float = 45.0, zfactor: float = 1.0) -> np.ndarray:
    gx, gy = gradients(dem * zfactor, cell)
    n = np.stack([-gx, -gy, np.ones_like(gx)], axis=-1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    a, e = np.radians(az), np.radians(alt)
    light = np.array([np.sin(a) * np.cos(e), np.cos(a) * np.cos(e), np.sin(e)])
    return np.clip(n @ light, 0, 1)


def resize_grid(a: np.ndarray, out: int, order: int = 3) -> np.ndarray:
    if a.shape[0] == out:
        return a
    return ndimage.zoom(a, out / a.shape[0], order=order, mode="nearest")[:out, :out]


def poly_mask(poly_xy, n: int, size_m: float) -> np.ndarray:
    """Rasterise a polygon given in local metres onto an n x n north-up grid."""
    cell = size_m / n
    pts = [(x / cell, n - y / cell) for x, y in poly_xy]
    img = Image.new("L", (n, n), 0)
    ImageDraw.Draw(img).polygon(pts, fill=1, outline=1)
    return np.array(img, dtype=bool)


def polygon_area(poly) -> float:
    a = 0.0
    for i in range(len(poly)):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % len(poly)]
        a += x1 * y2 - x2 * y1
    return abs(a) / 2.0


def polygon_perimeter(poly, closed: bool = True) -> float:
    n = len(poly)
    return float(sum(np.hypot(poly[(i + 1) % n][0] - poly[i][0], poly[(i + 1) % n][1] - poly[i][1]) for i in range(n if closed else n - 1)))
