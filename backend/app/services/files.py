"""Upload inspection + preview helpers (PNG/JPG/GeoTIFF)."""
from __future__ import annotations

import io
from pathlib import Path

import numpy as np
from PIL import Image

ALLOWED = {".png", ".jpg", ".jpeg", ".tif", ".tiff"}


def read_image(path: Path) -> tuple[Image.Image, dict]:
    ext = path.suffix.lower()
    info = {"filename": path.name, "format": ext.lstrip(".").upper().replace("JPEG", "JPG"), "crs": None, "bounds": None, "georeferenced": False}
    if ext in (".tif", ".tiff"):
        import rasterio
        from rasterio.warp import transform_bounds

        with rasterio.open(path) as ds:
            info.update(width=ds.width, height=ds.height, format="GeoTIFF", bands=ds.count)
            arr = ds.read([1, 2, 3]) if ds.count >= 3 else np.repeat(ds.read(1)[None], 3, 0)
            arr = arr.astype(np.float32)
            if arr.dtype != np.uint8:
                lo, hi = np.percentile(arr, [1, 99]); arr = np.clip((arr - lo) / (hi - lo + 1e-9), 0, 1) * 255
            if ds.crs:
                info["crs"] = ds.crs.to_string(); info["georeferenced"] = True
                w, s, e, n = transform_bounds(ds.crs, "EPSG:4326", *ds.bounds)
                info["bounds"] = {"west": w, "south": s, "east": e, "north": n}
        return Image.fromarray(np.moveaxis(arr, 0, -1).astype(np.uint8)), info
    im = Image.open(path).convert("RGB")
    info.update(width=im.size[0], height=im.size[1], bands=3)
    return im, info


def preview_png(path: Path, max_px: int = 640) -> bytes:
    im, _ = read_image(path); im.thumbnail((max_px, max_px)); buf = io.BytesIO(); im.save(buf, "PNG"); return buf.getvalue()
