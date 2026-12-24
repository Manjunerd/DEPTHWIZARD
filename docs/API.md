# DepthWizard API

Base URL `http://localhost:8000`. Interactive docs: `/docs` (Swagger) and `/redoc`.
Every analysis endpoint takes `project_id` (default `demo`). Local coordinates: **x east, y north, metres from the scene's south-west corner**; lat/lon use a local tangent-plane approximation (EPSG:4326 in files).

## Two route shapes, one implementation
Every endpoint below is served at its flat path (what this app's frontend and test suite use) **and** at an
equivalent `/api/projects/{project_id}/...` nested path, listed in the right-hand column where it differs.
The nested routes are a thin wrapper in `app/api/routes.py` (search for `alias = APIRouter(...)`) calling the
exact same handler — both shapes return identical responses for identical inputs.

| Method | Path | Purpose | Nested alias |
|---|---|---|---|
| GET | `/api/health` | Status, version, active providers | — |
| GET | `/api/capabilities` | What's actually configured: depth backend, whether calibration/LLM/news-API are available, GPU/paid-API requirements (both always `false`), storage kind | — |
| GET | `/api/projects` | All projects (demo, uploads, GAMUS tiles) | — |
| POST | `/api/projects` | Create an empty project (`{name}`); upload into it separately, or use `POST /api/upload` to do both in one call | — |
| POST | `/api/upload` | Multipart: `primary` (PNG/JPG/GeoTIFF), `additional[]` (0-3), `directions` (JSON list), `primary_direction`, `name`. Returns the project with per-file metadata (size, format, CRS, bounds) | `POST .../upload` (uploads into an existing project id) |
| POST | `/api/process` | `{project_id, mode}` mode = `demo_replay` or `estimate` (`heuristic` is a legacy alias for `estimate`; which estimator runs is set by `DEPTH_BACKEND`). Starts the asynchronous 12-stage pipeline | `POST .../process` |
| GET | `/api/project/{id}` | Project + live pipeline state (`stages[]`, `progress`, `log`) + scene summary (stats, legends, calibration, layer URLs) once ready | `GET /api/projects/{id}` |
| GET | — | Images/status as separate calls | `GET .../images`, `GET .../status` |
| POST | `/api/project/{id}/reset` | Drop saved GCPs / measurements / calibration changes | — |
| DELETE | `/api/project/{id}` | Delete an uploaded project | `DELETE /api/projects/{id}` |
| GET | `/api/project/{id}/file/{i}/preview` | PNG preview of an uploaded file | — |
| POST | `/api/depth` | Depth-estimation output summary + layer URL | `GET .../depth` |
| POST | `/api/dsm` | DSM/DEM summary, grid URLs, GeoTIFF export URL | `GET .../dsm`; also `GET .../terrain` (full stats) |
| POST | `/api/calibrate` | Re-fit scale/offset from the enabled GCPs; bumps `version` (elevation, slope, contours, building heights all change) | `POST .../calibrate` |
| GET/POST | `/api/gcp` | List / add a GCP (`lat`,`lon` or `px`,`py` or `x`,`y`, plus `elevation`, optional `label`) | `GET/POST .../gcps` |
| PATCH/DELETE | `/api/gcp/{id}` | Enable/disable (`{enabled}`) / delete. Coordinates/elevation are immutable once created — delete and re-add to change them, so a calibration's residual history stays honest | `PUT` (enabled only) / `DELETE .../gcps/{id}` |
| GET | `/api/buildings` | Buildings: footprint, ground/roof elevation, height, area, confidence + summary | `GET .../buildings` |
| GET | — | Single building | `GET .../buildings/{building_id}` |
| GET | `/api/slope` | `?x&y` (or `lat&lon`) point query: elevation, slope deg/%, aspect, confidence, land cover, building; `stats=true` adds scene slope statistics | `GET .../slope`, `GET .../elevation/query` |
| GET | `/api/contours` | `?interval=5\|10\|20&format=xy\|geojson` | `GET .../contours` |
| POST | `/api/measure` | `{type: point\|distance\|area\|height\|profile, points_xy \| points_lonlat, label?, save?}` | `POST .../measure/{distance,area,height}` |
| POST | `/api/measure/profile` | `{points_xy, samples?, save?}` -> elevation/surface/slope sampled along a polyline | `POST .../measure/profile` |
| GET/DELETE | `/api/measurements[/{id}]` | Saved measurements | — |
| POST | `/api/shadows` | `{date, time?, utc_offset?}` -> sun azimuth/elevation every 10 min, sunrise/sunset, per-building shadow lengths. Response always notes this is simulated illumination, not validated solar analysis | `POST .../shadow` |
| GET | `/api/timeseries` | Years, image URLs, change records (buildings/roads/terrain/vegetation); `available:false` with no `years` if a project has no multi-temporal data | `GET .../timeseries`, `POST .../timeseries/compare` (filters the change log to a year range) |
| POST | `/api/chat` | `{message, context:{point, building_id, view_mode}}` -> answer computed from scene data, plus `locate` and `generated_by` (which backend answered) | `POST .../chat` |
| POST | `/api/caption` | `{query, point?, building_id?}` -> query-aware description; `ai_generated:true` and `label` always disclose the fallback | `POST .../caption` |
| GET | `/api/news` | `?category=` Demo News Feed via the provider abstraction; `demo:true`/`feed` name disclose it isn't live | — |
| GET | `/api/accuracy` | Demo/synthetic evaluation; `available:false` + an explanatory `message` for projects without reference data (never a fabricated score) | `GET .../accuracy` |
| GET | `/api/export` | `?format=` one of `depth_png elevation_png slope_png dsm_png hillshade_png confidence_png geojson buildings_geojson contours_geojson measurements_geojson dsm_tif dem_tif glb obj report_html report_md` (or `list`) | `POST .../export` (creates + returns a `download_url`), `GET .../exports`, `GET .../exports/{export_id}/download` |
| GET | `/api/datasets` | Demo + GAMUS adapter info (license, real folder layout, what GAMUS does *not* provide) | — |
| POST | `/api/datasets/gamus/load` | `{sample_id}` -> new project from a GAMUS tile (HDF5) | — |
| GET | `/api/layer/{id}/{name}.png` | Rendered layer: depth, elevation, dsm, slope, hillshade, confidence | — |
| GET | `/api/asset/{id}/{key}` | Imagery: `rgb`, `rgb_2023/2025/2026`, `view_*` | — |
| GET | `/api/grid/{id}/{dem\|dsm}` | Raw float32 little-endian grid (row 0 = north), size in `X-Grid-Width` | — |
| GET | `/api/vectors` | Roads, water, trees for the 3D viewer | — |

Errors are JSON `{detail: "..."}` with 404 (unknown project/resource), 409 (project not processed, or demo
deletion refused), 422 (invalid input — including out-of-bounds coordinates, too few GCPs, too few measurement
points, or an unsupported upload format/size).
