"""GAMUS dataset adapter (https://huggingface.co/datasets/earthflow/GAMUS).

Verified against the actual Hugging Face repository (inspected directly, not assumed) before writing this:
  - License: CC-BY-4.0. Source paper: "GAMUS: A Geometry-aware Multi-modal Semantic Segmentation Benchmark for
    Remote Sensing Data" (arXiv:2305.14914). 11,507 tiles across 5 US cities (Oklahoma, Washington DC,
    Philadelphia, Jacksonville, New York City); the published split totals ~5,900 tiles (train/val/test).
  - Top-level layout is images/, heights/, classes/, each further split into train/, val/, test/.
  - Every modality -- RGB, height AND the class labels -- is stored as HDF5 (.h5), NOT PNG/TIFF as an earlier
    version of this adapter assumed. Observed filenames follow <CITY>_<row>_<col>_RGB.h5 under images/, with
    matching tiles expected under heights/ and classes/ for the same <CITY>_<row>_<col> stem.
  - Height values are nDSM (DSM minus DTM from LiDAR, i.e. height ABOVE GROUND), not an absolute elevation
    datum -- confirmed by the paper's data-collection section. The adapter therefore always treats GAMUS
    height tiles as above-ground-level (AGL) unless GAMUS_HEIGHT_IS_AGL=false is explicitly set.
  - The exact internal HDF5 dataset key for each modality was NOT independently confirmed (no PyTorch
    dataloader source was inspected; the dataset card only points to github.com/EarthNets/RSI-MMSegmentation).
    `_read_h5` therefore auto-detects the key: if the file has exactly one dataset, it uses that; otherwise it
    tries a short list of likely names and raises a clear, actionable error listing the keys actually present
    so a user can set GAMUS_HEIGHT_DATASET_KEY correctly rather than silently misreading the array.
  - GAMUS ships no building footprints, no camera/calibration metadata, and no absolute elevation reference.
    Building footprints below are therefore DERIVED locally (a height threshold + connected components over
    the nDSM), the same approach already used for other non-building-labelled sources in this app -- they are
    not part of the dataset and are labelled as derived, not as ground truth.

With GAMUS_DIR unset, this adapter uses a small synthetic sample in GAMUS-style layout (demo/gamus_sample) so
the whole integration path -- UI, API, project pipeline -- is demonstrable offline without the real ~80 GB
dataset. The synthetic sample is written as HDF5 too, so it exercises the exact same read path as real data.
"""
from __future__ import annotations

import json
from pathlib import Path

import h5py
import numpy as np
from PIL import Image
from scipy import ndimage

from ..config import settings
from . import scene_builder
from .scene_store import PRIOR_AB, get_registry

URL = "https://huggingface.co/datasets/earthflow/GAMUS"
PAPER = "arXiv:2305.14914 (GAMUS: A Geometry-aware Multi-modal Semantic Segmentation Benchmark for Remote Sensing Data)"
LIKELY_KEYS = ("data", "image", "rgb", "height", "ndsm", "agl", "array", "img", "dataset")


def sample_dir() -> Path:
    return settings.demo_dir / "gamus_sample"


def _write_h5(path: Path, arr: np.ndarray, key: str = "data"):
    with h5py.File(path, "w") as f:
        f.create_dataset(key, data=arr, compression="gzip", compression_opts=4)


def ensure_sample():
    """Build a small, synthetic, GAMUS-*style* sample (HDF5, correct folder layout) from the demo scene.
    This is NOT real GAMUS data -- every artifact is labelled synthetic end to end."""
    d = sample_dir()
    if (d / "tile_meta.json").exists():
        return
    sc = get_registry().get_scene("demo")
    for split in ("train", "val", "test"):
        for sub in ("images", "heights", "classes"): (d / sub / split).mkdir(parents=True, exist_ok=True)
    tiles = {"NANDI_00_01": ((128, 87), "val"), "NANDI_00_02": ((0, 256), "train"), "NANDI_00_03": ((256, 122), "test")}
    ndsm_full = (sc.truth_dsm - sc.truth_dem).astype(np.float32); rgb = np.asarray(sc.rgb_image("rgb"))
    for stem, ((r0, c0), split) in tiles.items():
        rgb_tile = rgb[r0 * 2:(r0 + 256) * 2, c0 * 2:(c0 + 256) * 2].astype(np.uint8)
        nd = ndimage.zoom(ndsm_full[r0:r0 + 256, c0:c0 + 256], 2, order=1).astype(np.float32)
        cls = np.repeat(np.repeat(sc.landcover[r0:r0 + 256, c0:c0 + 256], 2, 0), 2, 1).astype(np.uint8)
        _write_h5(d / "images" / split / f"{stem}_RGB.h5", rgb_tile)
        _write_h5(d / "heights" / split / f"{stem}_AGL.h5", nd)
        _write_h5(d / "classes" / split / f"{stem}_CLS.h5", cls)
    (d / "tile_meta.json").write_text(json.dumps({
        "synthetic": True, "note": "GAMUS-style sample (HDF5, correct folder layout) derived from the synthetic Nandipur scene. NOT real GAMUS data.",
        "gsd_m": 2.0, "height_is_agl": True, "dataset_key": "data",
    }))


def _read_h5(path: Path, preferred_key: str = "") -> np.ndarray:
    with h5py.File(path, "r") as f:
        keys = list(f.keys())
        if not keys:
            raise ValueError(f"{path.name}: HDF5 file has no datasets")
        if preferred_key and preferred_key in f:
            return np.asarray(f[preferred_key][()])
        if len(keys) == 1:
            return np.asarray(f[keys[0]][()])
        for k in LIKELY_KEYS:
            if k in f:
                return np.asarray(f[k][()])
        raise ValueError(f"{path.name}: could not auto-detect which of {keys} to read. Set GAMUS_HEIGHT_DATASET_KEY (or the equivalent for this modality) to one of these keys.")


class GamusAdapter:
    def __init__(self):
        self.using_demo = not settings.gamus_dir
        self.root = sample_dir() if self.using_demo else Path(settings.gamus_dir)
        self.split = "val" if self.using_demo else settings.gamus_split
        self.img_dir = self.root / settings.gamus_images_subdir / self.split
        self.h_dir = self.root / settings.gamus_heights_subdir / self.split
        self.cls_dir = self.root / settings.gamus_classes_subdir / self.split
        meta = self.root / "tile_meta.json"
        self.meta = json.loads(meta.read_text()) if meta.exists() else {}
        self.gsd = self.meta.get("gsd_m", settings.gamus_gsd_m)
        self.height_is_agl = self.meta.get("height_is_agl", settings.gamus_height_is_agl)
        self.h5_key = self.meta.get("dataset_key") or settings.gamus_height_dataset_key

    def list_samples(self) -> list[str]:
        if not self.img_dir.exists(): return []
        return sorted(p.stem.removesuffix("_RGB") for p in self.img_dir.glob("*_RGB.h5"))[:200]

    def info(self) -> dict:
        s = self.list_samples()
        return {
            "dataset": "GAMUS", "url": URL, "paper": PAPER, "license": "CC-BY-4.0", "using_demo_sample": self.using_demo, "root": str(self.root), "split": self.split,
            "found": self.root.exists(), "sample_count": len(s), "samples": s[:50], "gsd_m": self.gsd, "height_is_agl": self.height_is_agl, "file_format": "HDF5 (.h5) for every modality",
            "expected_layout": {"images": f"{settings.gamus_images_subdir}/{self.split}/<TILE>_RGB.h5", "heights": f"{settings.gamus_heights_subdir}/{self.split}/<TILE>_AGL.h5", "classes": f"{settings.gamus_classes_subdir}/{self.split}/<TILE>_CLS.h5"},
            "not_provided_by_dataset": ["building footprints (derived locally via height threshold)", "camera/calibration metadata", "an absolute elevation datum (heights are AGL/nDSM, not elevation)"],
            "note": ("Demo sample is synthetic GAMUS-style HDF5 data, not the real dataset." if self.using_demo
                      else "Reading local GAMUS files. The HDF5 internal dataset key is auto-detected; set GAMUS_HEIGHT_DATASET_KEY if detection fails. Verify GSD and city/tile naming against the files actually downloaded."),
        }

    def read(self, stem: str):
        rp, hp, cp = self.img_dir / f"{stem}_RGB.h5", self.h_dir / f"{stem}_AGL.h5", self.cls_dir / f"{stem}_CLS.h5"
        if not rp.exists() or not hp.exists():
            raise FileNotFoundError(f"tile '{stem}' needs both {rp.name} and {hp.name} under {self.root} (split '{self.split}')")
        rgb_arr = _read_h5(rp, self.h5_key)
        if rgb_arr.dtype != np.uint8:
            lo, hi = np.percentile(rgb_arr, [1, 99]); rgb_arr = np.clip((rgb_arr.astype(np.float32) - lo) / (hi - lo + 1e-6), 0, 1) * 255
        if rgb_arr.ndim == 2: rgb_arr = np.repeat(rgb_arr[..., None], 3, -1)
        rgb = Image.fromarray(rgb_arr.astype(np.uint8))
        h = _read_h5(hp, self.h5_key).astype(np.float32)
        lab = _read_h5(cp, self.h5_key).astype(np.uint8) if cp.exists() else None
        return rgb, h, lab

    def load_sample(self, stem: str) -> dict:
        rgb, h, lab = self.read(stem)
        reg = get_registry(); proj = reg.new_project(f"GAMUS {stem}", source="gamus"); pid = proj["id"]; root = reg.scene_root(pid)
        s = min(rgb.size); rgb = rgb.crop((0, 0, s, s)); h = h[:s, :s]
        if s > 1024: rgb = rgb.resize((1024, 1024), Image.LANCZOS); h = ndimage.zoom(h, 1024 / s, order=1); s = 1024
        n = 256 if s <= 512 else 512
        h_g = ndimage.zoom(h, n / h.shape[0], order=1)
        size_m = s * self.gsd; X, Y = np.meshgrid(np.linspace(0, 1, n), np.linspace(1, 0, n))
        # GAMUS supplies no absolute elevation datum; an arbitrary, clearly-synthetic base plane is used so the
        # scene has *some* DEM to calibrate against -- this base is NOT from GAMUS and must not be read as real elevation.
        base = 150 + 2.0 * X + 1.0 * Y
        agl = h_g if self.height_is_agl else h_g - h_g.min()
        dsm = base + agl
        a, b = PRIOR_AB; to_rel = lambda z: ((z - b) / a).astype(np.float32)
        bl = _buildings(agl, size_m, n, to_rel(base), to_rel(dsm))
        lc = np.asarray(Image.fromarray(lab).resize((n, n), Image.NEAREST)) if lab is not None else None
        depth = np.clip((dsm - dsm.min()) / (np.ptp(dsm) + 1e-6), 0, 1)
        scene_builder.write_scene(root, sid=pid, name=f"GAMUS {stem}", kind="gamus", rgb=rgb, rel_dem=to_rel(base), rel_dsm=to_rel(dsm), depth_pred=depth, confidence=np.full((n, n), 0.9, np.float32), size_m=size_m,
                                  buildings=bl, landcover=lc, processing={"mode": "gamus_reference", "estimator": "reference heights (no model run)", "trained_model": False},
                                  warnings=["Heights are the dataset's reference nDSM/AGL values, not model predictions.",
                                            "GAMUS provides no absolute elevation datum: the base elevation plane is a synthetic placeholder, not real terrain elevation.",
                                            "Georeference is assumed (demo origin); GAMUS tiles carry no CRS in this adapter.",
                                            "Building footprints are derived locally from a height threshold, not supplied by the dataset."] + (["Synthetic GAMUS-style sample, not real GAMUS data."] if self.using_demo else []),
                                  description=f"Tile '{stem}' (split '{self.split}') loaded through the GAMUS adapter.", is_synthetic=self.using_demo)
        proj["status"] = "ready"; proj["mode"] = "gamus_reference"; proj["files"] = [{"role": "primary", "filename": f"{stem}", "direction": "Nadir", "width": s, "height": s, "format": "GAMUS tile (HDF5)", "crs": None, "bounds": None}]
        reg.save_index()
        return proj


def _buildings(ndsm, size_m, n, rel_ground, rel_dsm, thr=3.0, min_area=40.0):
    lab, k = ndimage.label(ndimage.binary_opening(ndsm > thr, iterations=1)); cell = size_m / n; out = []
    for i in range(1, k + 1):
        rr, cc = np.nonzero(lab == i)
        if len(rr) * cell * cell < min_area or len(out) >= 60: continue
        pts = np.c_[(cc + 0.5) * cell, size_m - (rr + 0.5) * cell]; c = pts.mean(0)
        w, v = np.linalg.eigh(np.cov((pts - c).T) + np.eye(2) * 1e-6); proj = (pts - c) @ v
        lo, hi = proj.min(0), proj.max(0)
        corners = np.array([[lo[0], lo[1]], [hi[0], lo[1]], [hi[0], hi[1]], [lo[0], hi[1]]]) @ v.T + c
        m = lab == i
        out.append({"id": f"B-{len(out)+1:03d}", "name": "Detected structure", "type": "residential", "built_year": None, "footprint": [[round(float(x), 2), round(float(y), 2)] for x, y in corners],
                    "rel_ground": float(np.median(rel_ground[m])), "rel_roof": float(np.percentile(rel_dsm[m], 90)), "confidence": 0.9})
    return out
