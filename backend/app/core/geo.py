"""Local tangent-plane geo transform used consistently across the whole prototype.

Local metres: x = east, y = north, origin at the south-west corner of the scene.
Image pixels:  u = right, v = down (row 0 = north).
Grid cells:    col = x/cell, row = (size - y)/cell   (row 0 = north)
lat/lon use a simple equirectangular approximation (fine for a ~2 km demo scene).
"""
from __future__ import annotations

import math

import numpy as np

M_PER_DEG_LAT = 111_320.0


class GeoTransform:
    def __init__(self, lat0: float, lon0: float, size_m: float):
        self.lat0, self.lon0, self.size_m = float(lat0), float(lon0), float(size_m)
        self.lat_c = self.lat0 + self.size_m / 2 / M_PER_DEG_LAT
        self.m_per_deg_lon = M_PER_DEG_LAT * math.cos(math.radians(self.lat_c))

    def xy_to_lonlat(self, x, y):
        return self.lon0 + np.asarray(x) / self.m_per_deg_lon, self.lat0 + np.asarray(y) / M_PER_DEG_LAT

    def lonlat_to_xy(self, lon, lat):
        return (np.asarray(lon) - self.lon0) * self.m_per_deg_lon, (np.asarray(lat) - self.lat0) * M_PER_DEG_LAT

    def ll(self, x: float, y: float) -> tuple[float, float]:
        lon, lat = self.xy_to_lonlat(x, y)
        return float(lon), float(lat)

    def xy(self, lon: float, lat: float) -> tuple[float, float]:
        x, y = self.lonlat_to_xy(lon, lat)
        return float(x), float(y)

    @property
    def bounds(self) -> dict:
        west, south = self.ll(0, 0)
        east, north = self.ll(self.size_m, self.size_m)
        return {"west": west, "south": south, "east": east, "north": north}

    @property
    def center(self) -> dict:
        lon, lat = self.ll(self.size_m / 2, self.size_m / 2)
        return {"lat": lat, "lon": lon}

    def affine(self, n: int):
        """Rasterio-style affine (west-up) for an n x n raster in EPSG:4326."""
        from rasterio.transform import from_origin

        b = self.bounds
        return from_origin(b["west"], b["north"], (b["east"] - b["west"]) / n, (b["north"] - b["south"]) / n)
