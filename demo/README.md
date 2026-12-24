# DepthWizard demo data package - "Nandipur Test Region"

**Everything here is synthetic.** The place, elevations, buildings, imagery, news and metrics are invented for demonstration.
Regenerate with `python backend/scripts/generate_demo_data.py` (deterministic, seed 2026). The backend also regenerates the package automatically if this folder is missing.

Scene: 2048 m x 2048 m; imagery 1024 px (2 m/px); elevation grids 512 x 512 (4 m cells); EPSG:4326 (local tangent approximation).
Demo elevation values: valley/river ~120-150 m, urban plateau ~150-190 m, hill ~190-357 m.

| File | What it is |
|---|---|
| `satellite_scene.png` | Current (2026) synthetic optical image: fields, forest, river, roads, buildings with shadows, quarry |
| `satellite_scene_2023/2025/2026.png` | Time series. Differences: new buildings, roads, quarry excavation, forest clearing, new cropland |
| `view_south_oblique.png`, `view_north_oblique.png` | Additional off-nadir views (perspective-warped from the scene) |
| `depth_map.png` | Simulated estimator's relative depth output (colourised) |
| `elevation_map.png` | Calibrated bare-earth elevation, hypsometric tint + relief |
| `dsm_map.png` | Calibrated surface model (incl. buildings/canopy), shaded |
| `slope_map.png` | Bare-earth slope (0-45 deg) |
| `hillshade.png` | Surface hillshade |
| `confidence_map.png` | Per-pixel confidence (low near water, building edges, shadows, steep ground) |
| `dsm.tif`, `dem.tif` | Float32 GeoTIFFs (EPSG:4326, metres) of the calibrated DSM/DEM |
| `buildings.json` | 28 detected buildings. Footprints are the *detected* polygons; `rel_ground`/`rel_roof` are raw relative-depth values that the app turns into metres through the current GCP calibration |
| `buildings.geojson` | Same buildings with calibrated heights as GeoJSON |
| `roads.geojson` | 17 road segments (class, width, year built, bridge spans, `points_xy` local metres) |
| `water.geojson` | River centreline with width and per-vertex water level |
| `trees.json` | 690 tree instances for 3D vegetation |
| `contours.geojson` | 10 m contours from the calibrated DEM (the API generates 5/10/20 m on demand) |
| `measurements.geojson` | 4 pre-saved measurements (distance, area, B-014 height, summit point) |
| `gcp.json` | 6 demo ground control points (survey noise sigma 0.35 m) |
| `timeseries.json` | Change records per category/period (polygons or lines, area, confidence) |
| `metadata.json`, `scene.json` | Acquisition, CRS, bounds, regions, processing mode, disclaimers |
| `news.json` | 14 fictional local articles (labelled Demo News Feed) |
| `accuracy.json` | Snapshot of the demo evaluation (the API recomputes it live after recalibration) |
| `gamus_sample/` | Three GAMUS-style tiles in the **real GAMUS layout** (`images/`, `heights/`, `classes/`, split `train/val/test`, every modality as HDF5) cut from the synthetic scene. Created on first use of the dataset adapter — see the root README's "Connecting GAMUS" section for how this maps to the real ~80 GB dataset |
| `_internal/arrays.npz` | Simulator internals: ground truth DEM/DSM, raw relative depth/DSM (model output), confidence, land cover. `truth_buildings.json`: true footprints/heights used only for the accuracy demo |

## How the numbers relate
Truth (`truth_dem/dsm`) -> simulated model output `rel = (truth + smooth bias + tilt + noise - 100) / 300` -> GCP calibration fits `elevation = a*rel + b` (recovers ~300 / ~100 from the 6 GCPs, RMSE ~1.1 m). Without GCPs the app uses an assumed scale (260 / 95) which is visibly wrong (MAE ~14 m): add/disable GCPs in the workspace and press Recalibrate to see every elevation, slope, contour and building height change.
