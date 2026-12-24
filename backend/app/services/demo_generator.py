"""Procedural generator for the DepthWizard synthetic demo package ("Nandipur Test Region").

Everything is FICTIONAL / SYNTHETIC. Elevations, buildings, roads, imagery and metrics are demo values.
Run:  python -m app.services.demo_generator   (or backend/scripts/generate_demo_data.py)

Ground truth (true DEM/DSM, true building footprints) is produced first. The "model output" that the
app works with (relative depth / relative DSM) is then simulated from the truth with realistic error
(smooth bias field, tilt, fine noise, blurred building edges) so calibration + accuracy are meaningful.
"""
from __future__ import annotations

import json
import math
import zlib
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage
from scipy.spatial import ConvexHull, cKDTree

from ..core import raster
from ..core.geo import GeoTransform

SIZE_M = 2048.0
N = 512
CELL = SIZE_M / N
IMG = 1024
MPP = SIZE_M / IMG
LAT0, LON0 = 17.9700, 79.5800
SEED = 2026
SUN_AZ, SUN_EL = 135.0, 52.0
A0, B0 = 300.0, 100.0  # true relation elevation = A0*rel + B0 (unknown to the app; recovered by GCP calibration)
TF = GeoTransform(LAT0, LON0, SIZE_M)

DISCLAIMER = "SYNTHETIC DEMO DATA - fictional location. Elevations, heights, imagery, news and metrics are demonstration values, not real measurements."


# --------------------------------------------------------------------------- utils
def smoothstep(a, b, t):
    t = np.clip((np.asarray(t) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def g2(u, v, cu, cv, su, sv):
    return np.exp(-(((u - cu) / su) ** 2 + ((v - cv) / sv) ** 2) / 2)


def fbm(rng, n, base_sigma, octaves=5, persistence=0.5):
    out = np.zeros((n, n)); amp, tot = 1.0, 0.0
    for o in range(octaves):
        z = ndimage.gaussian_filter(rng.standard_normal((n, n)), max(base_sigma / (2 ** o), 0.6), mode="wrap")
        out += amp * z / (z.std() + 1e-9); tot += amp; amp *= persistence
    out /= tot
    return out / (out.std() + 1e-9)


def chaikin(pts, it=2):
    pts = [tuple(p) for p in pts]
    for _ in range(it):
        new = [pts[0]]
        for a, b in zip(pts[:-1], pts[1:]):
            new += [(0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]), (0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1])]
        new.append(pts[-1]); pts = new
    return pts


def densify(pts, step=8.0):
    out = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        d = math.hypot(b[0] - a[0], b[1] - a[1]); k = max(int(d // step), 1)
        out += [(a[0] + (b[0] - a[0]) * i / k, a[1] + (b[1] - a[1]) * i / k) for i in range(1, k + 1)]
    return out


def rot(pt, ang, c):
    ca, sa = math.cos(ang), math.sin(ang)
    x, y = pt[0], pt[1]
    return (c[0] + x * ca - y * sa, c[1] + x * sa + y * ca)


def river_y(x):
    u = np.asarray(x) / SIZE_M
    return SIZE_M * (0.21 + 0.055 * np.sin(2 * np.pi * (u * 1.25 + 0.15)) + 0.018 * np.sin(2 * np.pi * u * 3.3 + 1.0))


URBAN_C = (0.42 * SIZE_M, 0.50 * SIZE_M)
GRID_ANG = math.radians(12)
QUARRY_C = (1330.0, 1420.0)
CLEAR_C = (1160.0, 1280.0)
NEWFIELD = (180.0, 560.0, 420.0, 700.0)  # x0,y0,x1,y1


# --------------------------------------------------------------------------- terrain
def build_terrain(rng):
    xs = (np.arange(N) + 0.5) * CELL; ys = SIZE_M - (np.arange(N) + 0.5) * CELL
    X, Y = np.meshgrid(xs, ys); u, v = X / SIZE_M, Y / SIZE_M
    base = 128 + 42 * smoothstep(0.10, 0.62, v) + 6 * u
    hill = (178 * g2(u, v, 0.74, 0.80, 0.13, 0.15) + 88 * g2(u, v, 0.12, 0.86, 0.10, 0.10)
            + 46 * g2(u, v, 0.90, 0.48, 0.08, 0.14) + 34 * g2(u, v, 0.55, 0.72, 0.07, 0.06))
    h = base + hill
    n1, n2 = fbm(rng, N, 42, 5), fbm(rng, N, 18, 4)
    hw = np.clip(hill / 60, 0, 1)
    h = h + n1 * (2.0 + 8.0 * hw) + hw * 5.0 * (1 - np.abs(n2) - 0.5)
    # river + floodplain
    xl = np.linspace(-60, SIZE_M + 60, 1000)
    tree = cKDTree(np.c_[xl, river_y(xl)])
    d, idx = tree.query(np.c_[X.ravel(), Y.ravel()])
    d = d.reshape(N, N); xr = xl[idx].reshape(N, N)
    fp = 136 - 7 * xr / SIZE_M
    w = np.exp(-(d / 260) ** 2)
    h = h * (1 - w) + (fp + 0.012 * np.maximum(d - 60, 0)) * w
    h -= 9 * np.exp(-(d / 40) ** 2)
    wl = fp - 4.5
    # urban plateau: gently flattened
    r = np.hypot(X - URBAN_C[0], Y - URBAN_C[1]); wu = np.exp(-(r / 320) ** 2) * 0.85
    h = h * (1 - wu) + ndimage.gaussian_filter(h, 7) * wu
    # quarry (2026 state): two benches cut into the hill flank
    qa = math.radians(30); dx, dy = X - QUARRY_C[0], Y - QUARRY_C[1]
    qx, qy = dx * math.cos(qa) + dy * math.sin(qa), -dx * math.sin(qa) + dy * math.cos(qa)
    qr = np.hypot(qx / 78, qy / 56)
    quarry_cut = 6.5 * (1 - smoothstep(0.86, 1.0, qr)) + 6.0 * (1 - smoothstep(0.50, 0.62, qr))
    h -= quarry_cut
    quarry_mask = qr < 1.0
    h = np.maximum(h, 117.5)
    water = (h < wl) & (d < 160)
    return dict(X=X, Y=Y, dem=h.astype(np.float32), river_d=d, water=water, wl=wl, quarry_mask=quarry_mask, quarry_cut=quarry_cut.astype(np.float32), xr=xr, hill=hill)


# --------------------------------------------------------------------------- roads
def build_roads(terr):
    roads = []
    def add(rid, name, cls, width, pts, year=2000, smooth=2, dirt=False):
        p = densify(chaikin(pts, smooth) if smooth else pts, 8.0)
        roads.append(dict(id=rid, name=name, **{"class": cls}, width=width, year_built=year, points=[(float(x), float(y)) for x, y in p]))
    add("R-01", "NH Nandipur Highway", "highway", 10, [(0, 780), (350, 830), (700, 760), (1000, 735), (1400, 790), (1750, 760), (2048, 820)])
    add("R-02", "Bridge Road", "primary", 8, [(690, 60), (700, 330), (705, 420), (700, 520), (720, 760), (760, 900)])
    add("R-03", "Hill Road", "secondary", 6, [(1180, 1060), (1300, 1150), (1420, 1200), (1500, 1310), (1440, 1340), (1520, 1400), (1600, 1440), (1560, 1520), (1640, 1560), (1600, 1640), (1580, 1700)], smooth=2)
    add("R-04", "Quarry Access Road", "track", 5, [(1465, 1290), (1400, 1350), (1335, 1410)], year=2025, smooth=1)
    add("R-05", "Ring Road South", "secondary", 7, [(1250, 760), (1235, 880), (1195, 990), (1180, 1060)], year=2026)
    add("R-06", "Farm Track West", "track", 4, [(80, 560), (250, 620), (420, 600), (560, 520)])
    add("R-07", "Farm Track East", "track", 4, [(1500, 250), (1700, 300), (1900, 330)])
    # rotated urban street grid
    A = [-300, -150, 0, 150, 300]; B = [-220, -110, 0, 110, 220]
    for i, a in enumerate(A):
        cls, wd = ("secondary", 7) if a == 0 else ("street", 5)
        add(f"S-N{i+1}", "Market Avenue" if a == 0 else f"{i+1} Cross Street", cls, wd, [rot((a, -330), GRID_ANG, URBAN_C), rot((a, 330), GRID_ANG, URBAN_C)], smooth=0)
    for j, b in enumerate(B):
        cls, wd = ("secondary", 7) if b == 0 else ("street", 5)
        add(f"S-E{j+1}", "Central Avenue" if b == 0 else f"Ring Street {j+1}", cls, wd, [rot((-380, b), GRID_ANG, URBAN_C), rot((380, b), GRID_ANG, URBAN_C)], smooth=0)
    # bridge spans: stretches where the road runs over water
    wmask = ndimage.binary_dilation(terr["water"], iterations=3)
    for r in roads:
        spans, start = [], None; s = 0.0; pts = r["points"]
        for k, (x, y) in enumerate(pts):
            if k: s += math.hypot(x - pts[k - 1][0], y - pts[k - 1][1])
            c, rr = int(x / CELL), int((SIZE_M - y) / CELL)
            inw = 0 <= c < N and 0 <= rr < N and wmask[rr, c]
            if inw and start is None: start = s
            if not inw and start is not None: spans.append([round(start - 12, 1), round(s + 12, 1)]); start = None
        r["bridge_spans"] = spans
    return roads


def road_mask(roads, margin=6.0, until_year=9999):
    img = Image.new("L", (N, N), 0); d = ImageDraw.Draw(img)
    for r in roads:
        if r["year_built"] > until_year: continue
        px = [(x / CELL, N - y / CELL) for x, y in r["points"]]
        d.line(px, fill=1, width=max(int((r["width"] + margin) / CELL), 1))
    return np.array(img, dtype=bool)


# --------------------------------------------------------------------------- buildings
BTYPES = {
    "residential": [(178, 108, 84), (196, 190, 178), (118, 138, 158), (206, 200, 190), (164, 96, 78)],
    "commercial": [(212, 212, 206), (176, 182, 188), (196, 176, 150)],
    "industrial": [(158, 164, 168), (140, 150, 156)],
    "institutional": [(206, 184, 150), (190, 170, 140)],
}


def rect_poly(cx, cy, w, h, ang):
    c = (cx, cy)
    return [rot((dx, dy), ang, c) for dx, dy in [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]]


def place_buildings(rng, terr, roads):
    occupied = road_mask(roads, margin=10) | terr["water"]
    occ_b = np.zeros((N, N), bool)
    A = [-300, -150, 0, 150, 300]; B = [-220, -110, 0, 110, 220]
    cands = []
    for i in range(4):
        for j in range(4):
            a0, a1, b0, b1 = A[i] + 14, A[i + 1] - 14, B[j] + 14, B[j + 1] - 14
            cands.append((a0, a1, b0, b1))
    out = []
    def try_place(a0, a1, b0, b1, w, h, height, btype, year, tries=40, ang_j=2.0):
        for _ in range(tries):
            a = rng.uniform(a0 + w / 2, a1 - w / 2); b = rng.uniform(b0 + h / 2, b1 - h / 2)
            ang = GRID_ANG + math.radians(rng.normal(0, ang_j))
            c = rot((a, b), GRID_ANG, URBAN_C)
            poly = rect_poly(c[0], c[1], w, h, ang)
            m = raster.poly_mask(poly, N, SIZE_M)
            m_d = ndimage.binary_dilation(m, iterations=1)
            if (m_d & (occupied | occ_b)).any(): continue
            occ_b[:] |= m_d
            out.append(dict(poly=poly, height=float(height), type=btype, year=year, ab=(a, b))); return True
        return False
    # institutional + industrial specials
    try_place(A[1] + 14, A[2] - 14, B[3] + 14, B[4] - 14, 52, 34, 11.2, "institutional", 2012, tries=80)
    try_place(A[3] + 14, A[4] - 14, B[0] + 14, B[1] - 14, 62, 38, 15.8, "institutional", 2010, tries=80)
    ind = 0
    for (cx, cy, w, h, ht) in [(1240, 690, 64, 34, 10.5), (1360, 700, 52, 30, 8.8)]:
        poly = rect_poly(cx, cy, w, h, math.radians(3))
        m = raster.poly_mask(poly, N, SIZE_M)
        if not (ndimage.binary_dilation(m) & (occupied | occ_b)).any():
            occ_b |= ndimage.binary_dilation(m); out.append(dict(poly=poly, height=ht, type="industrial", year=2018, ab=None)); ind += 1
    for (a0, a1, b0, b1) in cands:
        ctr = math.hypot((a0 + a1) / 2, (b0 + b1) / 2)
        n = int(rng.choice([1, 2, 2, 3])) if ctr < 330 else int(rng.choice([1, 1, 2]))
        for _ in range(n):
            central = ctr < 190
            w = rng.uniform(16, 34) if central else rng.uniform(10, 24)
            h = rng.uniform(16, 32) if central else rng.uniform(10, 20)
            height = np.clip(rng.normal(24 - ctr * 0.035, 6.0) if central else rng.normal(9.5, 3.0), 4.0, 36.0)
            btype = rng.choice(["commercial", "residential"], p=[0.6, 0.4]) if central else "residential"
            try_place(a0, a1, b0, b1, w, h, height, btype, 2015 + int(rng.integers(0, 8)))
    # order north-west -> south-east and cap to 28
    out.sort(key=lambda b: (-np.mean([p[1] for p in b["poly"]]) // 60, np.mean([p[0] for p in b["poly"]])))
    out = out[:28]
    # newest buildings = those farthest from the centre
    far = sorted(range(len(out)), key=lambda i: -math.hypot(np.mean([p[0] for p in out[i]["poly"]]) - URBAN_C[0], np.mean([p[1] for p in out[i]["poly"]]) - URBAN_C[1]))
    for rank, i in enumerate(far[:8]):
        out[i]["year"] = 2024 if rank < 2 else (2025 if rank < 5 else 2026)
    for k, b in enumerate(out): b["id"] = f"B-{k+1:03d}"
    if len(out) >= 14: out[13]["height"] = 18.7
    if len(out) >= 1: out[0]["height"] = 17.6
    tallest = int(np.argmax([b["height"] for b in out])); out[tallest]["height"] = max(out[tallest]["height"], 34.2)
    return out


# --------------------------------------------------------------------------- landcover / vegetation
LC = dict(bare=0, crop=1, forest=2, scrub=3, urban=4, water=5)


def build_landcover(rng, terr, roads, blds):
    dem, slope = terr["dem"], raster.slope_deg(terr["dem"], CELL)
    X, Y = terr["X"], terr["Y"]
    n_for, n_crop, n_urb = fbm(rng, N, 30, 4), fbm(rng, N, 25, 4), fbm(rng, N, 22, 3)
    lc = np.full((N, N), LC["scrub"], np.uint8)
    flat = slope < 9
    crop = flat & (dem < 218) & (n_crop > -0.55)
    lc[crop] = LC["crop"]
    forest = ((dem > 196) & (slope < 42) & (n_for > -0.35 + 0.9 * (1 - smoothstep(196, 265, dem)))) | ((terr["river_d"] < 95) & (terr["river_d"] > 38) & (n_for > -0.2))
    forest = forest | ((np.hypot(X - CLEAR_C[0], Y - CLEAR_C[1]) < 100) & (slope < 40))
    lc[forest] = LC["forest"]
    lc[(dem > 322 + 9 * n_for) | (slope > 33)] = LC["bare"]
    r = np.hypot(X - URBAN_C[0], Y - URBAN_C[1])
    lc[r < 345 * (1 + 0.16 * n_urb)] = LC["urban"]
    lc[terr["quarry_mask"]] = LC["bare"]
    lc[terr["water"]] = LC["water"]
    return lc


def build_veg_height(rng, lc):
    n = fbm(rng, N, 6, 3)
    veg = np.zeros((N, N), np.float32)
    veg[lc == LC["forest"]] = (11.5 + 2.6 * n)[lc == LC["forest"]]
    veg[lc == LC["crop"]] = 0.6; veg[lc == LC["scrub"]] = 0.9
    return np.clip(veg, 0, 16)


def build_trees(rng, lc, terr, roads, blds):
    trees = []
    ys, xs = np.nonzero(lc == LC["forest"])
    sel = rng.choice(len(xs), size=min(520, len(xs)), replace=False)
    for k in sel:
        x = (xs[k] + rng.random()) * CELL; y = SIZE_M - (ys[k] + rng.random()) * CELL
        trees.append(dict(x=round(float(x), 1), y=round(float(y), 1), h=round(float(rng.uniform(8, 15)), 1), r=round(float(rng.uniform(3.2, 5.6)), 1), kind="broadleaf" if rng.random() < 0.7 else "conifer"))
    bmask = np.zeros((N, N), bool)
    for b in blds: bmask |= ndimage.binary_dilation(raster.poly_mask(b["poly"], N, SIZE_M), iterations=2)
    rmask = road_mask(roads, margin=8)
    count = 0
    while count < 170:  # urban street/garden trees
        a, bb = rng.uniform(-350, 350), rng.uniform(-260, 260)
        x, y = rot((a, bb), GRID_ANG, URBAN_C)
        c, rr = int(x / CELL), int((SIZE_M - y) / CELL)
        if not (0 <= c < N and 0 <= rr < N) or bmask[rr, c] or rmask[rr, c] or terr["water"][rr, c]: continue
        trees.append(dict(x=round(float(x), 1), y=round(float(y), 1), h=round(float(rng.uniform(5, 9)), 1), r=round(float(rng.uniform(2.2, 3.6)), 1), kind="broadleaf")); count += 1
    return trees


# --------------------------------------------------------------------------- rendering (RGB)
YEAR_STATE = {
    2023: dict(bld=2023, roads=2023, quarry=0.0, clear=0.0, newfield=0.0),
    2025: dict(bld=2025, roads=2025, quarry=0.4, clear=0.45, newfield=1.0),
    2026: dict(bld=2026, roads=2026, quarry=1.0, clear=1.0, newfield=1.0),
}


def nearest_up(a, k=2):
    return np.repeat(np.repeat(a, k, 0), k, 1)


def render_rgb(seed, terr, lc0, roads, blds, trees, year, veg_noise):
    st = YEAR_STATE[year]
    rng = np.random.default_rng(seed)
    xs = (np.arange(IMG) + 0.5) * MPP; ys = SIZE_M - (np.arange(IMG) + 0.5) * MPP
    Xi, Yi = np.meshgrid(xs, ys)
    lc = lc0.copy()
    # year-specific land-cover edits (kept at grid resolution so they upsample consistently)
    X, Y = terr["X"], terr["Y"]
    nf = (X > NEWFIELD[0]) & (X < NEWFIELD[2]) & (Y > NEWFIELD[1]) & (Y < NEWFIELD[3]) & (lc != LC["water"])
    lc[nf] = LC["crop"] if st["newfield"] else LC["scrub"]
    d_clear = np.hypot(X - CLEAR_C[0], Y - CLEAR_C[1]); rad = 100 * math.sqrt(st["clear"]) if st["clear"] else 0
    lc[(d_clear < rad) & (lc == LC["forest"])] = LC["bare"]
    qa = math.radians(30); dx, dy = X - QUARRY_C[0], Y - QUARRY_C[1]
    qr = np.hypot((dx * math.cos(qa) + dy * math.sin(qa)) / 78, (-dx * math.sin(qa) + dy * math.cos(qa)) / 56)
    if st["quarry"] == 0:
        lc[(qr < 1) & (lc == LC["bare"])] = LC["forest"]
        dem_y = terr["dem"] + terr["quarry_cut"]
    else:
        rq = math.sqrt(st["quarry"]); lc[(qr < rq) & (lc != LC["water"])] = LC["bare"]
        dem_y = np.where(qr < rq, terr["dem"], terr["dem"] + terr["quarry_cut"])
    dem_up = ndimage.zoom(dem_y, IMG / N, order=1)
    L = nearest_up(lc)
    rgb = np.zeros((IMG, IMG, 3), np.float32)
    hi = ndimage.gaussian_filter(rng.standard_normal((IMG, IMG)), 1.1); hi /= hi.std()
    mid = ndimage.zoom(veg_noise, IMG / N, order=1)
    grain = ndimage.gaussian_filter(rng.standard_normal((IMG, IMG)), 0.6); grain /= grain.std()
    # cropland patchwork
    ang = math.radians(23); ru = Xi * math.cos(ang) + Yi * math.sin(ang); rv = -Xi * math.sin(ang) + Yi * math.cos(ang)
    ix, iy = np.floor(ru / 95).astype(np.int64), np.floor(rv / 95).astype(np.int64)
    fid = ((ix * 73856093) ^ (iy * 19349663)) % 1000
    pal = np.array([(112, 140, 72), (140, 158, 84), (168, 160, 96), (96, 124, 66), (183, 170, 110), (128, 150, 80), (150, 140, 84), (102, 132, 78)], np.float32)
    crop_col = pal[fid % 8]
    stripe = np.where(fid % 2 == 0, np.sin(2 * np.pi * rv / 7.0), np.sin(2 * np.pi * ru / 7.0))
    crop_col = crop_col * (1 + 0.05 * stripe[..., None] + 0.03 * hi[..., None])
    forest_col = np.array([42, 70, 44], np.float32)[None, None] * (0.86 + 0.16 * hi[..., None] + 0.08 * mid[..., None])
    scrub_col = np.array([124, 132, 84], np.float32)[None, None] * (0.92 + 0.06 * hi[..., None] + 0.05 * mid[..., None])
    bare_col = np.array([150, 138, 122], np.float32)[None, None] * (0.92 + 0.08 * hi[..., None])
    urban_col = np.array([158, 152, 140], np.float32)[None, None] * (0.94 + 0.05 * hi[..., None] + 0.04 * mid[..., None])
    for key, col in (("crop", crop_col), ("forest", forest_col), ("scrub", scrub_col), ("bare", bare_col), ("urban", urban_col)):
        m = L == LC[key]; rgb[m] = np.broadcast_to(col, (IMG, IMG, 3))[m]
    # quarry / clearing: pale exposed soil
    qmask = nearest_up((lc == LC["bare"]) & ((qr < 1.02) | (d_clear < 102)))
    rgb[qmask] = np.array([176, 164, 150], np.float32) * (0.93 + 0.07 * hi[qmask][:, None])
    # water with depth tint and sandy banks
    wat = L == LC["water"]
    depth_up = ndimage.zoom(np.clip(terr["wl"] - terr["dem"], 0, 5), 2, order=1)
    tint = np.clip(depth_up / 4.5, 0, 1)[..., None]
    wcol = (1 - tint) * np.array([70, 116, 118], np.float32) + tint * np.array([28, 62, 82], np.float32)
    rgb[wat] = (wcol * (0.95 + 0.05 * grain[..., None]))[wat]
    dist = ndimage.distance_transform_edt(~wat) * MPP
    sand = (~wat) & (dist < 9)
    rgb[sand] = rgb[sand] * 0.45 + np.array([170, 152, 116], np.float32) * 0.55
    # relief shading (sun from the south-east, matches building shadows)
    hs = raster.hillshade(dem_up, MPP, az=SUN_AZ, alt=SUN_EL, zfactor=2.4)
    rgb *= np.clip(1 + (hs - hs.mean()) * 2.8, 0.5, 1.55)[..., None]
    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).convert("RGBA")
    # roads
    d = ImageDraw.Draw(img)
    def px(p): return ((p[0]) / MPP, (SIZE_M - p[1]) / MPP)
    for r in roads:
        if r["year_built"] > st["roads"]: continue
        pts = [px(p) for p in r["points"]]; w = max(r["width"] / MPP, 1.4)
        edge = {"highway": (64, 64, 68), "primary": (70, 70, 74), "secondary": (78, 78, 82), "street": (96, 94, 92), "track": (138, 116, 84)}[r["class"]]
        core = {"highway": (100, 100, 104), "primary": (104, 104, 108), "secondary": (110, 110, 114), "street": (128, 124, 118), "track": (166, 140, 104)}[r["class"]]
        d.line(pts, fill=edge + (255,), width=int(w + 2), joint="curve"); d.line(pts, fill=core + (255,), width=int(w), joint="curve")
        if r["class"] in ("highway", "primary"):
            for i in range(0, len(pts) - 1, 2):
                if (i // 2) % 3 != 2: d.line([pts[i], pts[i + 1]], fill=(198, 190, 120, 255), width=1)
    # tree canopies
    tl = Image.new("RGBA", (IMG, IMG), (0, 0, 0, 0)); td = ImageDraw.Draw(tl)
    for t in trees:
        cx, cy = px((t["x"], t["y"])); rr = max(t["r"] / MPP, 1.2)
        td.ellipse([cx - rr + 1, cy - rr + 1, cx + rr + 1, cy + rr + 1], fill=(20, 34, 20, 90))
        col = (34, 64, 38, 255) if t["kind"] == "conifer" else (52, 92, 46, 255)
        td.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=col)
        td.ellipse([cx - rr * .5 - 0.5, cy - rr * .55 - 0.5, cx + rr * .1, cy + rr * .05], fill=(84, 122, 68, 200))
    img = Image.alpha_composite(img, tl)
    # building shadows then roofs
    sh = Image.new("RGBA", (IMG, IMG), (0, 0, 0, 0)); sd = ImageDraw.Draw(sh)
    L_per_h = 1.0 / math.tan(math.radians(SUN_EL))
    vis = [b for b in blds if b["year"] <= st["bld"]]
    for b in vis:
        ln = b["height"] * L_per_h
        dxm, dym = -math.sin(math.radians(SUN_AZ)) * ln, -math.cos(math.radians(SUN_AZ)) * ln
        pts = np.array([px(p) for p in b["poly"]]); moved = pts + np.array([dxm / MPP, -dym / MPP])
        allp = np.vstack([pts, moved]); hull = ConvexHull(allp)
        sd.polygon([tuple(allp[i]) for i in hull.vertices], fill=(10, 12, 16, 150))
    sh = sh.filter(ImageFilter.GaussianBlur(0.8)); img = Image.alpha_composite(img, sh)
    d = ImageDraw.Draw(img)
    for b in vis:
        pts = [px(p) for p in b["poly"]]
        col = BTYPES[b["type"]][zlib.crc32(b["id"].encode()) % len(BTYPES[b["type"]])]
        d.polygon(pts, fill=col + (255,), outline=tuple(int(c * 0.62) for c in col) + (255,))
        c = np.mean(pts, axis=0); a, bb = (np.array(pts[0]) + np.array(pts[3])) / 2, (np.array(pts[1]) + np.array(pts[2])) / 2
        d.line([tuple(a), tuple(bb)], fill=tuple(min(int(c_ * 1.12), 255) for c_ in col) + (255,), width=1)
    out = np.asarray(img.convert("RGB"), dtype=np.float32)
    out = ndimage.gaussian_filter(out, (0.55, 0.55, 0)) + grain[..., None] * 1.6
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)), lc


# --------------------------------------------------------------------------- oblique "additional views"
def perspective_coeffs(src, dst):
    A = []
    for (x, y), (u, v) in zip(dst, src):
        A += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
    sol = np.linalg.lstsq(np.array(A, float), np.array(src, float).reshape(-1), rcond=None)[0]
    return sol.tolist()


def oblique(img: Image.Image, rotate_k: int, out=(1024, 640)):
    im = img.rotate(90 * rotate_k)
    src = [(0, 0), (IMG, 0), (IMG, IMG), (0, IMG)]
    dst = [(out[0] * 0.20, 0), (out[0] * 0.80, 0), (out[0], out[1]), (0, out[1])]
    co = perspective_coeffs(src, dst)
    v = im.transform(out, Image.PERSPECTIVE, co, Image.BICUBIC)
    sky = Image.new("RGB", out, (186, 196, 206)); mask = Image.new("L", out, 0)
    ImageDraw.Draw(mask).polygon(dst, fill=255)
    sky.paste(v, (0, 0), mask)
    return sky


# --------------------------------------------------------------------------- main generation
def generate(out_dir: Path | str, seed: int = SEED, quiet: bool = False):
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "_internal").mkdir(exist_ok=True)
    log = (lambda *a: None) if quiet else print
    rng = np.random.default_rng(seed)
    log("terrain ...")
    terr = build_terrain(rng)
    roads = build_roads(terr)
    blds = place_buildings(rng, terr, roads)
    log(f"buildings placed: {len(blds)}")
    # flatten pads under buildings (bare earth is level under a structure)
    dem = terr["dem"].copy()
    bmasks = []
    for b in blds:
        m = raster.poly_mask(b["poly"], N, SIZE_M); bmasks.append(m)
        pad = ndimage.binary_dilation(m, iterations=2)
        b["ground"] = float(np.median(dem[m])) if m.any() else float(dem[int(b["poly"][0][1] // CELL)])
        dem[pad] = 0.6 * b["ground"] + 0.4 * dem[pad]; dem[m] = b["ground"]
    terr["dem"] = dem
    lc = build_landcover(rng, terr, roads, blds)
    veg = build_veg_height(rng, lc)
    trees = build_trees(rng, lc, terr, roads, blds)
    truth_dsm = dem + veg
    for b, m in zip(blds, bmasks):
        truth_dsm[m] = b["ground"] + b["height"]
    truth_dsm[terr["water"]] = dem[terr["water"]]
    # ---- simulated model output (relative units) ----
    X, Y = terr["X"], terr["Y"]
    err_low = fbm(rng, N, 90, 3) * 1.3
    tilt = (X / SIZE_M - 0.5) * 2.4 + (Y / SIZE_M - 0.5) * 1.6
    fine = ndimage.gaussian_filter(rng.standard_normal((N, N)), 0.8) * 0.35
    pred_dsm = ndimage.gaussian_filter(truth_dsm, 0.9) + err_low + tilt + fine
    pred_dem = ndimage.gaussian_filter(dem, 1.4) + err_low + tilt + fine * 0.6
    rel_dsm = ((pred_dsm - B0) / A0).astype(np.float32); rel_dem = ((pred_dem - B0) / A0).astype(np.float32)
    lo, hi = np.percentile(rel_dsm, [1, 99])
    depth = np.clip((ndimage.gaussian_filter(rel_dsm, 1.2) - lo) / (hi - lo), 0, 1) ** 0.9
    depth = np.clip(depth + 0.05 * fbm(rng, N, 60, 3) + ndimage.gaussian_filter(rng.standard_normal((N, N)), 1.5) * 0.03, 0, 1).astype(np.float32)
    # ---- RGB (all years) + shadow mask for confidence ----
    veg_noise = fbm(np.random.default_rng(seed + 7), N, 30, 4)
    imgs = {}
    for yr in (2023, 2025, 2026):
        log(f"render {yr} ...")
        imgs[yr], _ = render_rgb(seed + 1, terr, lc, roads, blds, trees, yr, veg_noise)
    lc2026 = lc.copy()
    # confidence
    gx, gy = raster.gradients(ndimage.gaussian_filter(truth_dsm, 0.8), CELL)
    edge = np.clip(np.hypot(gx, gy) / 1.6, 0, 1)
    shadow = np.zeros((N, N), bool); k = 1 / math.tan(math.radians(SUN_EL))
    for b in blds:
        ln = b["height"] * k; dxm, dym = -math.sin(math.radians(SUN_AZ)) * ln, -math.cos(math.radians(SUN_AZ)) * ln
        pts = np.array(b["poly"]); moved = pts + np.array([dxm, dym]); allp = np.vstack([pts, moved]); hull = ConvexHull(allp)
        shadow |= raster.poly_mask([tuple(allp[i]) for i in hull.vertices], N, SIZE_M)
    sl = raster.slope_deg(dem, CELL)
    conf = (0.95 - 0.34 * ndimage.gaussian_filter(edge, 0.8) - 0.30 * ndimage.gaussian_filter(terr["water"].astype(float), 1.2) - 0.12 * np.clip(sl / 35, 0, 1)
            - 0.10 * ndimage.gaussian_filter(shadow.astype(float), 1.0) - 0.05 * (lc == LC["forest"]) + ndimage.gaussian_filter(rng.standard_normal((N, N)), 3) * 0.02)
    conf = np.clip(conf, 0.32, 0.98).astype(np.float32)
    np.savez_compressed(out / "_internal" / "arrays.npz", rel_dem=rel_dem, rel_dsm=rel_dsm, depth_pred=depth, confidence=conf, landcover=lc2026, truth_dem=dem.astype(np.float32), truth_dsm=truth_dsm.astype(np.float32))
    # ---- building records (detected footprints = truth + small detection error) ----
    b_rows, truth_rows = [], []
    for b, tm in zip(blds, bmasks):
        pts = np.array(b["poly"]); c = pts.mean(0)
        sc = 1 + rng.normal(0, 0.03); a = math.radians(rng.normal(0, 0.8)); sh_ = rng.normal(0, 0.9, 2)
        R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
        det = ((pts - c) * sc) @ R.T + c + sh_
        dm = raster.poly_mask([tuple(p) for p in det], N, SIZE_M)
        inner = ndimage.binary_erosion(dm, iterations=1) if dm.sum() > 12 else dm
        rg = float(np.median(rel_dem[dm])) if dm.any() else float(rel_dem[int(c[1] // CELL)])
        rr = float(np.percentile(rel_dsm[inner], 60)) if inner.any() else rg
        cm = float(conf[dm].mean()) if dm.any() else 0.7
        cf = float(np.clip(cm * (0.93 + 0.06 * rng.random()) + 0.10, 0.62, 0.96))
        names = {"residential": "Residential block", "commercial": "Commercial building", "industrial": "Industrial shed", "institutional": "Public institution"}
        b_rows.append(dict(id=b["id"], name=names[b["type"]], type=b["type"], built_year=int(b["year"]), footprint=[[round(float(x), 2), round(float(y), 2)] for x, y in det],
                           rel_ground=rg, rel_roof=rr, confidence=round(cf, 3)))
        truth_rows.append(dict(id=b["id"], footprint=[[float(x), float(y)] for x, y in b["poly"]], ground=b["ground"], height=b["height"]))
    (out / "buildings.json").write_text(json.dumps({"synthetic": True, "note": DISCLAIMER, "buildings": b_rows}, indent=1))
    (out / "_internal" / "truth_buildings.json").write_text(json.dumps(truth_rows))
    # ---- vector data ----
    def ll_line(pts): return [[*TF.ll(x, y)] for x, y in pts]
    feats = []
    for r in roads:
        feats.append({"type": "Feature", "properties": {k: r[k] for k in ("id", "name", "class", "width", "year_built", "bridge_spans")} | {"points_xy": [[round(x, 1), round(y, 1)] for x, y in r["points"]]},
                      "geometry": {"type": "LineString", "coordinates": [[round(a, 7), round(b, 7)] for a, b in ll_line(r["points"])]}})
    (out / "roads.geojson").write_text(json.dumps({"type": "FeatureCollection", "name": "roads (synthetic)", "features": feats}))
    xl = np.arange(-40, SIZE_M + 41, 16.0); yl = river_y(xl); fpl = 136 - 7 * xl / SIZE_M - 4.5
    wf = {"type": "Feature", "properties": {"id": "W-01", "name": "Nandi River", "kind": "river", "width_m": 92.0, "points_xy": [[round(float(a), 1), round(float(b), 1)] for a, b in zip(xl, yl)], "level_m": [round(float(z), 2) for z in fpl]},
          "geometry": {"type": "LineString", "coordinates": [[round(a, 7), round(b, 7)] for a, b in ll_line(list(zip(xl, yl)))]}}
    (out / "water.geojson").write_text(json.dumps({"type": "FeatureCollection", "name": "water (synthetic)", "features": [wf]}))
    (out / "trees.json").write_text(json.dumps({"synthetic": True, "trees": trees}))
    # ---- imagery ----
    imgs[2026].save(out / "satellite_scene.png")
    for yr in (2023, 2025, 2026): imgs[yr].save(out / f"satellite_scene_{yr}.png")
    oblique(imgs[2026], 0).save(out / "view_south_oblique.png"); oblique(imgs[2026], 2).save(out / "view_north_oblique.png")
    # ---- GCPs: greedy spread on open, gently-sloped ground, with elevation leverage ----
    cand = np.argwhere((sl < 6) & (lc2026 != LC["water"]) & (lc2026 != LC["urban"]) & (~road_mask(roads, 14)))
    cand = cand[(cand[:, 0] > 12) & (cand[:, 0] < N - 12) & (cand[:, 1] > 12) & (cand[:, 1] < N - 12)]
    el = dem[cand[:, 0], cand[:, 1]]; chosen = [int(np.argmin(el)), int(np.argmax(el))]
    feat = np.c_[cand[:, 1] * CELL, (N - cand[:, 0]) * CELL, el * 3.0]
    while len(chosen) < 6:
        dmin = np.min(np.linalg.norm(feat[:, None, :] - feat[chosen][None], axis=2), axis=1); chosen.append(int(np.argmax(dmin)))
    gcps = []
    for k, ci in enumerate(chosen):
        r_, c_ = cand[ci]; x, y = (c_ + 0.5) * CELL, SIZE_M - (r_ + 0.5) * CELL; lon, lat = TF.ll(x, y)
        gcps.append(dict(id=f"GCP-{k+1:02d}", label=f"GCP-{k+1:02d}", x=round(x, 2), y=round(y, 2), px=round(x / MPP, 1), py=round((SIZE_M - y) / MPP, 1), lat=round(lat, 7), lon=round(lon, 7),
                         elevation=round(float(dem[r_, c_] + rng.normal(0, 0.35)), 2), accuracy_m=0.35, source="demo-survey (synthetic)", enabled=True))
    (out / "gcp.json").write_text(json.dumps({"synthetic": True, "gcps": gcps}, indent=1))
    # ---- time-series metadata ----
    changes = build_changes(blds, roads)
    ts = {"synthetic": True, "note": "Demonstration change data. Imagery for 2023/2025/2026 is synthetic; the DSM is a single 2026 model.", "years": [2023, 2025, 2026],
          "images": {"2023": "satellite_scene_2023.png", "2025": "satellite_scene_2025.png", "2026": "satellite_scene_2026.png"}, "changes": changes}
    (out / "timeseries.json").write_text(json.dumps(ts, indent=1))
    # ---- scene.json ----
    regions = [
        {"id": "valley", "name": "Nandi Valley", "bbox": [0, 0, 2048, 620], "description": "Low-lying floodplain around the Nandi River (demo values ~120-150 m)."},
        {"id": "urban", "name": "Nandipur Settlement", "bbox": [500, 690, 1230, 1360], "description": "Urban settlement on a gently sloping plateau (demo ~150-190 m)."},
        {"id": "hill", "name": "Bhairava Konda Hill", "bbox": [1150, 1080, 2048, 2048], "description": "Forested hill with a quarry on the south-west flank (demo ~190-350 m)."},
    ]
    meta = {
        "id": "demo", "name": "Nandipur Test Region", "kind": "demo", "is_synthetic": True, "district": "Nandipur District (fictional)", "region": "Fictional test region",
        "description": "Synthetic 2 km x 2 km scene: river valley, urban settlement, forested hill with a quarry, road network and 28 buildings.",
        "crs": "EPSG:4326 (WGS84, local tangent approximation)", "origin": {"lat0": LAT0, "lon0": LON0}, "size_m": SIZE_M, "img_px": IMG, "grid_n": N, "cell_m": CELL, "mpp": MPP,
        "bounds": TF.bounds, "center": TF.center, "acquisition": {"date": "2026-02-14", "sensor": "Synthetic optical sensor (demo)", "gsd_m": MPP, "sun_azimuth": SUN_AZ, "sun_elevation": SUN_EL, "off_nadir_deg": 0},
        "processing": {"mode": "demo_replay", "estimator": "Synthetic depth simulator", "trained_model": False},
        "regions": regions, "disclaimer": DISCLAIMER,
        "images": {"rgb": "satellite_scene.png", "rgb_2023": "satellite_scene_2023.png", "rgb_2025": "satellite_scene_2025.png", "rgb_2026": "satellite_scene_2026.png",
                   "view_south": "view_south_oblique.png", "view_north": "view_north_oblique.png"},
        "additional_views": [{"id": "view_south", "filename": "view_south_oblique.png", "direction": "South"}, {"id": "view_north", "filename": "view_north_oblique.png", "direction": "North"}],
        "warnings": ["Synthetic scene: all values are demonstration data.", "Vertical exaggeration in 3D is for visualisation only."],
    }
    (out / "scene.json").write_text(json.dumps(meta, indent=1))
    make_news(out)
    log("phase 2 (derived products) ...")
    from . import demo_products
    demo_products.write_all(out)
    log("done ->", out)
    return out


def build_changes(blds, roads):
    ch = []
    def circle(c, r, n=28): return [[round(c[0] + r * math.cos(2 * math.pi * i / n), 1), round(c[1] + r * math.sin(2 * math.pi * i / n), 1)] for i in range(n)]
    def bbox(poly, pad=4):
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        return [[min(xs) - pad, min(ys) - pad], [max(xs) + pad, min(ys) - pad], [max(xs) + pad, max(ys) + pad], [min(xs) - pad, max(ys) + pad]]
    for b in blds:
        if b["year"] >= 2024:
            ch.append(dict(id=f"CH-{len(ch)+1:02d}", category="Buildings", change_type="New construction", period="2023-2025" if b["year"] <= 2025 else "2025-2026", year=b["year"], geometry_type="polygon",
                           polygon=[[round(x, 1), round(y, 1)] for x, y in bbox(b["poly"])], area_m2=round(raster.polygon_area(b["poly"]), 0), description=f"New {b['type']} structure {b['id']} (est. {b['height']:.1f} m).", confidence=0.9, ref=b["id"]))
    for r in roads:
        if r["year_built"] >= 2025:
            length = sum(math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(r["points"][:-1], r["points"][1:]))
            ch.append(dict(id=f"CH-{len(ch)+1:02d}", category="Roads", change_type="New road segment", period="2023-2025" if r["year_built"] == 2025 else "2025-2026", year=r["year_built"], geometry_type="line",
                           line=[[round(x, 1), round(y, 1)] for x, y in r["points"]], width_m=r["width"], area_m2=round(length * r["width"], 0), description=f"{r['name']} built ({length:.0f} m).", confidence=0.86, ref=r["id"]))
    ch.append(dict(id=f"CH-{len(ch)+1:02d}", category="Terrain", change_type="Excavation (initial cut)", period="2023-2025", year=2025, geometry_type="polygon", polygon=circle(QUARRY_C, 47), area_m2=round(math.pi * 47 * 47 * 0.75, 0), description="Initial quarry cut on the hill flank.", confidence=0.83, ref="quarry"))
    ch.append(dict(id=f"CH-{len(ch)+1:02d}", category="Terrain", change_type="Excavation (expansion)", period="2025-2026", year=2026, geometry_type="polygon", polygon=circle(QUARRY_C, 78), area_m2=round(math.pi * 78 * 56 - math.pi * 47 * 47 * 0.75, 0), description="Quarry expanded; estimated bench depth ~12 m (demo).", confidence=0.85, ref="quarry"))
    ch.append(dict(id=f"CH-{len(ch)+1:02d}", category="Vegetation", change_type="Forest loss", period="2023-2025", year=2025, geometry_type="polygon", polygon=circle(CLEAR_C, 67), area_m2=round(math.pi * 67 * 67, 0), description="Tree cover removed on the hill's lower slope.", confidence=0.88, ref="clearing"))
    ch.append(dict(id=f"CH-{len(ch)+1:02d}", category="Vegetation", change_type="Forest loss", period="2025-2026", year=2026, geometry_type="polygon", polygon=circle(CLEAR_C, 100), area_m2=round(math.pi * (100 ** 2 - 67 ** 2), 0), description="Clearing extended outward.", confidence=0.88, ref="clearing"))
    x0, y0, x1, y1 = NEWFIELD
    ch.append(dict(id=f"CH-{len(ch)+1:02d}", category="Vegetation", change_type="Scrub converted to cropland", period="2023-2025", year=2025, geometry_type="polygon", polygon=[[x0, y0], [x1, y0], [x1, y1], [x0, y1]], area_m2=round((x1 - x0) * (y1 - y0), 0), description="New agricultural plots in the western valley.", confidence=0.8, ref="newfield"))
    return ch


def make_news(out: Path):
    def loc(x, y): lon, lat = TF.ll(x, y); return {"lat": round(lat, 6), "lon": round(lon, 6)}
    items = [
        ("Flood-preparedness drill held along the Nandi River", "Nandipur Chronicle (demo)", "2026-09-18", "Nandi River banks", (900, 440), "Disaster", "District teams rehearsed evacuation routes for low-lying farmland near the river. Officials asked residents to keep the Bridge Road corridor clear during the monsoon tail."),
        ("Landslide watch issued for Bhairava Konda Hill Road", "District Info Bureau (demo)", "2026-09-16", "Hill Road", (1500, 1310), "Heavy overnight rain prompted a precautionary watch on the switchback section of Hill Road. Geologists will review slope stability near the quarry access."),
        ("Weather bulletin: scattered showers, gusty winds this week", "District Weather Desk (demo)", "2026-09-20", "Nandipur", (900, 1000), "Scattered thunderstorms are expected through Thursday with gusty winds in the afternoons. River levels are being monitored."),
        ("Bridge Road resurfacing to begin next month", "Nandipur Chronicle (demo)", "2026-09-12", "Bridge Road", (700, 420), "Works will be carried out in night shifts to limit disruption. A temporary diversion will use the highway."),
        ("Ring Road South extension opens to traffic", "Public Works Update (demo)", "2026-08-29", "Ring Road South", (1220, 900), "The new link between the highway and Hill Road is open, cutting travel time to the hill villages."),
        ("Survey team maps quarry expansion on the hill flank", "Environment Watch (demo)", "2026-09-05", "Quarry, Bhairava Konda", (1330, 1420), "A remote-sensing survey documented the growth of the quarry pit over three years and recommended benching and re-vegetation plans."),
        ("Forest department flags tree clearing on lower slopes", "Environment Watch (demo)", "2026-08-22", "Hill lower slope", (1160, 1280), "Satellite comparison shows loss of canopy cover near the hill road. An inspection has been scheduled."),
        ("River clean-up drive draws 300 volunteers", "Nandipur Chronicle (demo)", "2026-09-08", "Nandi River", (1500, 500), "Volunteers removed several tonnes of waste from the river banks east of the highway."),
        ("New health centre wing approved for Nandipur", "District Info Bureau (demo)", "2026-09-01", "Nandipur Settlement", (1010, 1110), "The additional wing will add outpatient capacity for the growing settlement."),
        ("Land-use survey to update building records", "Revenue Office Notice (demo)", "2026-08-25", "Nandipur Settlement", (860, 1024), "Height-aware building records derived from satellite data will support planning and disaster-response mapping."),
        ("Weekend farmers' market moves to the school grounds", "Nandipur Chronicle (demo)", "2026-09-19", "Nandipur Settlement", (760, 1180), "Vendors will use the school grounds while the market square is repaved."),
        ("Heritage walk explores the old ridge temple trail", "Local Events Board (demo)", "2026-09-27", "Bhairava Konda", (1580, 1690), "A guided sunrise walk from the trailhead on Hill Road. Registration is free."),
        ("Water levels stable at Nandi River gauge", "District Weather Desk (demo)", "2026-09-21", "Nandi River gauge", (1200, 470), "Gauge readings remain below the warning mark; the next update is due this evening."),
        ("Highway lane markings refreshed between Nandipur and the industrial cluster", "Public Works Update (demo)", "2026-09-10", "NH Nandipur Highway", (1300, 760), "Crews completed repainting ahead of the festival season traffic."),
    ]
    arts = []
    names = ["Nandi River banks", "Hill Road", "Nandipur", "Bridge Road", "Ring Road South", "Quarry, Bhairava Konda", "Hill lower slope", "Nandi River", "Nandipur Settlement", "Nandipur Settlement", "Nandipur Settlement", "Bhairava Konda", "Nandi River gauge", "NH Nandipur Highway"]
    for i, row in enumerate(items):
        if len(row) == 7:
            h, s, d, lname, (x, y), cat, summ = row
        else:
            h, s, d, lname, (x, y), summ = row
            cat = ["Disaster", "Disaster", "Weather", "Infrastructure", "Infrastructure", "Environment", "Environment", "Environment", "Government", "Government", "Local events", "Local events", "Weather", "Infrastructure"][i]
        arts.append({"id": f"N-{i+1:03d}", "headline": h, "source": s, "date": d, "location": lname, "coordinates": loc(x, y), "xy": [x, y], "category": cat, "summary": summ, "demo": True})
    cats = ["Disaster", "Weather", "Infrastructure", "Environment", "Government", "Local events"]
    mapping = {"Bridge Road resurfacing to begin next month": "Infrastructure", "Ring Road South extension opens to traffic": "Infrastructure", "Highway lane markings refreshed between Nandipur and the industrial cluster": "Infrastructure",
               "New health centre wing approved for Nandipur": "Government", "Land-use survey to update building records": "Government", "Weekend farmers' market moves to the school grounds": "Local events", "Heritage walk explores the old ridge temple trail": "Local events"}
    for a in arts: a["category"] = mapping.get(a["headline"], a["category"])
    (out / "news.json").write_text(json.dumps({"feed": "Demo News Feed", "note": "Sample articles for the fictional Nandipur region. Not real news.", "categories": cats, "articles": arts}, indent=1))


if __name__ == "__main__":
    from ..config import settings
    generate(settings.demo_dir)
