# DepthWizard

**Single-View Height Estimation, Terrain Reconstruction & Interactive 3D Geospatial Intelligence**
SIH26175 (ISRO) · Space Technology / Disaster Management

A full-stack application that turns a single optical image into an estimated elevation surface, a textured
3D terrain, and a set of analysis tools (building heights, slope, contours, measurements, GCP calibration,
time series, an AI assistant) — all served by a FastAPI backend that is the single source of truth for every
project's data. It runs completely offline, without a GPU and without any paid API, using a large synthetic
demo dataset; every AI-facing part (depth estimation, the assistant, image captioning, news) is implemented
behind a small interface so a real model or live provider can be substituted later without touching the rest
of the app.

## Contents
- [Feature list](#feature-list)
- [Architecture](#architecture)
- [Tech stack](#tech-stack)
- [Project structure](#project-structure)
- [Prerequisites](#prerequisites)
- [Run it](#run-it)
- [Environment configuration](#environment-configuration)
- [Demo mode](#demo-mode)
- [The demo walkthrough (~5 minutes)](#the-demo-walkthrough-5-minutes)
- [API](#api)
- [Tests](#tests)
- [Docker](#docker)
- [Demo data structure](#demo-data-structure)
- [Replacing dummy components with real ones](#replacing-dummy-components-with-real-ones)
- [Connecting GAMUS](#connecting-gamus)
- [Intentionally simulated (not real)](#intentionally-simulated-not-real)
- [Known limitations](#known-limitations)

## Feature list
- Upload PNG/JPG/GeoTIFF (+ up to 3 additional viewing-direction images) or load the built-in demo scene
- 12-stage asynchronous processing pipeline with live, polled progress and per-stage status
- Relative depth estimation (non-georeferenced images) and GCP-based scale calibration to metric elevation
- Linked, synchronized 2D (SVG + rendered raster layers) and 3D (React Three Fiber) viewers
- 9 visualization layers: RGB, depth, elevation, DSM, slope, contours, hillshade, confidence, buildings
- Click-to-estimate building height (ground/roof/height/footprint/confidence), synced across both viewers
- Slope analysis, 5/10/20 m contours, point/distance/area/height/**profile-along-a-line** measurement tools
- Manual ground-control-point (GCP) workflow with least-squares calibration, residuals and a fit-quality status
- Accuracy dashboard (MAE/RMSE/IoU) — a labelled **demo/synthetic evaluation**, with an honest "not available"
  state for any project that has no reference data
- Terrain customization: vertical exaggeration, mesh resolution, texture, smoothing, DEM/DSM mesh source
- Orbit, first-person and drone/flythrough navigation (WASD, Q/E, arrow keys, on-screen pad, telemetry HUD)
- Sun/shadow simulator (real NOAA solar-position maths, real-time 3D shadows), clearly labelled as simulated
- Multi-year time-series comparison (side-by-side / swipe / pixel-difference) with a recorded change log
- A deterministic, scene-data-grounded AI assistant and a query-aware image captioner (both clearly labelled
  as the local rule-based fallback; an LLM can be swapped in behind the same interface)
- A "Demo News Feed" location-news panel behind a swappable provider interface
- A GAMUS dataset adapter (real dataset structure, verified against the source — see below)
- Export: layer PNGs, full/partial GeoJSON, calibrated DSM/DEM GeoTIFF, GLB/OBJ 3D export, HTML/Markdown report
- A visible backend-connectivity indicator ("Backend Connected" / "Backend Offline") with retry and automatic
  reconnect, and a dismissable banner when the backend is unreachable
- `GET /api/capabilities` reporting exactly what's configured (depth backend, GCP calibration availability,
  whether an LLM/news key is set, GPU/paid-API requirements) so the UI and API consumers never have to guess

## Architecture
```
USER
 |
 v
REACT + TYPESCRIPT FRONTEND  (Vite, Tailwind, Zustand, React Three Fiber/Three.js/Drei, Recharts)
 |
 |  REST / JSON / multipart upload          -- one centralized API client (src/api/client.ts),
 v                                             base URL from VITE_API_URL / Vite proxy
FASTAPI BACKEND                              -- /api/* (flat routes) + /api/projects/{id}/* (spec-contract aliases)
 |
 +--> api/routes.py            request validation (Pydantic), error normalization, CORS
 +--> services/files.py        image ingestion & validation (PNG/JPG/GeoTIFF, CRS/bounds, size limits)
 +--> services/pipeline.py     12-stage async processing pipeline + background thread
 +--> services/depth.py        DepthEstimator interface (HeuristicEstimator now, TorchEstimator stub)
 +--> services/scene_store.py  Scene (single source of truth per project) + calibration fit + Registry
 +--> services/terrain.py, slope.py, contours.py, buildings.py     derived analysis, all computed from Scene
 +--> services/measurements.py point / distance / area / height / profile, backend-authoritative
 +--> services/calibration.py  GCP CRUD + least-squares calibration + residual diagnostics
 +--> services/accuracy.py     MAE/RMSE/IoU vs. reference data, or an honest "unavailable" response
 +--> services/shadows.py      NOAA solar position, real-time 3D shadow casting
 +--> services/timeseries.py   multi-year imagery + recorded, categorized change log
 +--> services/chatbot.py, captioning.py, analysis_facts.py   deterministic, scene-grounded fallback AI
 +--> services/news.py         NewsProvider protocol (LocalJsonProvider now, ExternalApiProvider stub)
 +--> services/export.py       every export format, generated server-side, downloadable and verifiably real
 +--> services/gamus.py        GAMUS dataset adapter (verified real layout; synthetic fallback)
 |
 v
PERSISTENCE  (filesystem; see "Storage" below)
 +--> backend/app/data/projects.json, state/*.json   project registry + per-project GCPs/measurements
 +--> backend/app/data/projects/<id>/                uploaded images + generated rasters/vectors per project
 +--> demo/                                          the shipped synthetic demo package (committed)
```
**Architectural rules this app follows:** the backend is the source of truth for every project's data,
analysis result and export — the frontend never fabricates a terrain value, a measurement result or a
building height; it only holds short-lived UI state (selected tool, camera, which panel is open). Every
network call goes through the one API client in `src/api/client.ts`; the backend URL is configured via
`VITE_API_URL`, never hardcoded in a component.

### Storage
Project metadata, GCPs and measurements are flat JSON files under `backend/app/data/`; generated rasters and
uploaded images are plain files on disk. This keeps the initial setup to "Python + Node, no database server"
as asked for a student-team prototype, while staying upgrade-compatible: the registry (`scene_store.Registry`)
is the one place that reads/writes project metadata, so swapping its JSON-file backing for SQLite (and later
PostgreSQL/PostGIS + object storage) is a change to that one module, not a rewrite of the services or the API
contract above it. A `GET /api/capabilities` field (`storage`) reports the current backing honestly.

## Tech stack
**Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Three.js, React Three Fiber, Drei, Zustand, Recharts, lucide-react.
**Backend:** Python 3.11, FastAPI, Uvicorn, Pydantic v2, NumPy, SciPy, Pillow, Rasterio (GeoTIFF; bundles its
own GDAL, no system GDAL needed), contourpy, trimesh, h5py (GAMUS), python-dotenv, httpx.
**Testing:** pytest + FastAPI TestClient (backend, 50 tests), Vitest + Testing Library + React Three Test
Renderer (frontend, 20 tests, run against the live backend).
**Optional (`requirements-model.txt`):** PyTorch + `transformers`, only for `DEPTH_BACKEND=model`.
**Not currently used, despite being listed as available in the stack spec:** OpenCV, Open3D,
GeoPandas, PyProj, GDAL-python. The implemented pipeline does everything it needs with NumPy/SciPy/Pillow/
Rasterio and a small hand-written local tangent-plane transform (`core/geo.py`), which is lighter to install
and sufficient for the ~2 km demo scene. `services/depth.py` has a `TorchEstimator` stub ready for PyTorch
when a real model is added; see [Replacing dummy components](#replacing-dummy-components-with-real-ones).

## Project structure
```
depthwizard/
├── backend/
│   ├── app/
│   │   ├── main.py            FastAPI app, CORS, router mounting (flat + alias routers)
│   │   ├── config.py          Settings (env-driven)
│   │   ├── api/routes.py      all endpoints: flat /api/* plus /api/projects/{id}/* aliases
│   │   ├── models/schemas.py  Pydantic request models
│   │   ├── core/              geo transform, raster maths, colormaps
│   │   ├── services/          one module per concern (see Architecture above)
│   │   └── data/               <- gitignored: uploads, generated rasters, project registry
│   ├── tests/                 pytest suite (50 tests)
│   ├── requirements.txt
│   ├── .env.example
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── api/                typed client + response types
│   │   ├── store/useApp.ts     Zustand store (all persistent data comes from the API)
│   │   ├── lib/                 geo transform (mirrors core/geo.py), sun interpolation, flight input
│   │   ├── components/
│   │   │   ├── viewer/          Viewer2D, Viewer3D
│   │   │   ├── panels/          Inspect/Measure/Layers/Terrain/Sun/GCP/Ask
│   │   │   ├── pages/           Dashboard, Workspace, Datasets, Assistant, Accuracy, TimeSeries, News, Export, Settings
│   │   │   └── ui/               shared primitives
│   │   └── App.tsx
│   ├── tests/                  Vitest suite (20 tests)
│   ├── package.json
│   ├── .env.example
│   └── Dockerfile
├── demo/                       the shipped synthetic dataset (see demo/README.md)
├── docs/API.md                 full endpoint reference
├── docker-compose.yml
├── .gitignore
└── start.sh                    convenience script (Linux/macOS)
```

## Prerequisites
- Python 3.10+ (3.11 used in Docker)
- Node.js 18+
- No GPU required. No paid API key required for any feature to work.

## Run it
```bash
# 1. backend  (first start generates ./demo if missing, ~1 min)
cd backend
python3 -m venv .venv && source .venv/bin/activate   # optional but recommended
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# 2. frontend (second terminal)
cd frontend
npm install
npm run dev            # http://localhost:5173  (Vite proxies /api -> :8000)
```
`./start.sh` runs both on Linux/macOS. Once both are running:
- Frontend: **http://localhost:5173**
- API docs (OpenAPI/Swagger): **http://localhost:8000/docs**
- API health: **http://localhost:8000/api/health** · capabilities: **http://localhost:8000/api/capabilities**

The sidebar shows **Backend Connected** once the frontend reaches the API; if the backend isn't running or is
stopped later, it shows **Backend Offline** with a **Retry** action and a banner, and reconnects automatically
within a few seconds of the backend coming back (health is polled every 8s) — existing UI state (loaded scene,
selection) is preserved across a disconnect rather than cleared.

## Environment configuration
Copy `backend/.env.example` to `backend/.env` and `frontend/.env.example` to `frontend/.env.local`, then edit
as needed — both ship with every variable documented inline. Nothing needs to be set for demo mode; every
default makes the full feature set work offline.

Key backend variables: `DEMO_MODE`, `DEPTH_BACKEND` (`heuristic`|`torch`), `NEWS_PROVIDER` (`local`|`api`) +
`NEWS_API_URL`/`NEWS_API_KEY`, `ASSISTANT_BACKEND` (`rule`|`llm`) + `LLM_API_KEY`, `MAX_UPLOAD_MB`,
`MAX_IMAGE_PX`, the `GAMUS_*` variables (see [Connecting GAMUS](#connecting-gamus)). Key frontend variable:
`VITE_API_URL` (leave unset to use the Vite dev-server proxy).

## Demo mode
`DEMO_MODE=true` (the default) guarantees the built-in `demo` project is always present and fully populated —
imagery, depth, DSM, buildings, GCPs, measurements, a 3-year time series, accuracy data and news — generated
once on first backend start by `services/demo_generator.py` (deterministic, fixed seed) and served entirely
through the API, the same way any other project is. No React component hardcodes a demo number; every value
shown in the UI for the demo project was requested from the backend.

## The demo walkthrough (~5 minutes)
Press **Load Demo Scene**, then: RGB → **Depth** → **Elevation/DSM** → **3D Terrain** (Split layout keeps 2D
and 3D linked) → click **building B-014** (height, ground, roof, footprint, confidence; highlights in both
views) → **Slope** mode, click terrain → **Contours** (5/10/20 m) → **Measure** tools (point, distance, area,
height, and a line for an elevation **profile**) → **Terrain** tab (exaggeration, mesh resolution, texture,
DEM/DSM source, zoom to scene/region/building/selection/coordinates) → **Drone/First-person** navigation →
**Sun** tab (date, time slider, Play day) → **Time Series** (side-by-side, swipe, difference) → **GCP** tab
(add a deliberately wrong GCP, Recalibrate, watch elevation/slope/contours/building heights all change, then
remove it and recalibrate again) → **Accuracy** dashboard → **AI Assistant** / **Ask about this image** →
**News** → **Export**. **New Analysis** uploads your own PNG/JPG/GeoTIFF and runs the real 12-stage pipeline
with live progress against the heuristic estimator (see [Intentionally simulated](#intentionally-simulated-not-real)).

## API
Full reference: [docs/API.md](docs/API.md). Interactive docs: http://localhost:8000/docs.

Two equivalent route shapes are served, so the app matches both its own frontend's proven usage and a common
external REST convention:
- **Flat routes** (`/api/project/{id}`, `/api/buildings?project_id=...`, ...) — what this app's own frontend
  and the full test suite use.
- **`/api/projects/{project_id}/...` nested aliases** — a thin wrapper layer over the exact same handlers
  (see the bottom of `backend/app/api/routes.py`), for callers that expect that convention. Both shapes return
  identical responses for the same inputs; nothing is duplicated or can drift apart.

System: `GET /api/health`, `GET /api/capabilities`. Projects: `GET/POST /api/projects`, `GET/DELETE
/api/projects/{id}`. Then per-project: upload/images/process/status, depth/dsm/terrain/slope/contours/
elevation-query, buildings, gcps/calibrate, measure/{distance,area,height,profile}, shadow, timeseries(/compare),
accuracy, chat, caption, export(s). News: `GET /api/news`. All request/response shapes use Pydantic models and
return structured error details (never a raw stack trace) on 4xx/5xx.

## Tests
**Backend** (50 tests, pytest + FastAPI TestClient, isolated throwaway `DATA_DIR` per run):
```bash
cd backend
pip install -r requirements.txt   # includes pytest
python3 -m pytest tests/ -v
```
Covers: health/capabilities, project CRUD, upload validation (rejects bad extensions and corrupt files),
the full async heuristic and demo-replay pipelines end to end, depth/DSM/slope/contour/building queries,
the complete GCP lifecycle (add/toggle/delete) and calibration diagnostics, every measurement type including
`profile`, chatbot/captioning answers checked against the *actual* backend data (not just "did it respond"),
news demo-labelling, the accuracy dashboard's available/unavailable states, shadow simulation, time series,
**every export format producing a real, non-trivial, openable file**, and the GAMUS adapter.

**Frontend** (20 tests, Vitest + Testing Library + React Three Test Renderer, run against a live backend on
`:8000`):
```bash
# with the backend running on :8000
cd frontend
npm install
npx vitest run
```
Covers: full UI journey (load demo → all 9 view modes → building selection → all 5 measurement types → GCP
add/recalibrate/remove with before/after value checks → contour interval changes → sun controls → every page
renders → assistant answers → all workspace tabs), the 3D scene graph mounted with the real React Three Fiber
renderer (terrain, buildings, roads, water, trees, contours, markers, DSM-vs-DEM mesh source, drone-mode
camera motion), geometry correctness against real backend data, and the backend-connectivity indicator
(disconnect → "Backend Offline" + retry → reconnect → "Backend Connected", state preserved throughout).

## Docker
```bash
docker compose up --build
```
Frontend: http://localhost:5173 · Backend: http://localhost:8000 · Docs: http://localhost:8000/docs.
The backend image bakes the demo dataset in at build time (fast cold start); `backend_data` is a named volume
so uploaded projects survive a container restart. For active development, the plain `uvicorn --reload` +
`npm run dev` workflow above has much faster reload than rebuilding images — Docker here is a deployment-style
path, not the primary dev loop. Configure provider keys via a `.env` file read by Compose (see
`docker-compose.yml`'s `environment:` block) rather than baking them into the image.

## Demo data structure
See [demo/README.md](demo/README.md) for every file. The generator produces ground truth first, then
*simulates* an estimator's output as **relative** depth with realistic bias/tilt/noise. The app converts
relative → metres through a least-squares GCP calibration, so calibration, accuracy and building heights are
real computations against that simulated-but-known-imperfect input, not lookups.

## Replacing dummy components with real ones
| Now (dummy) | Where | Replace with |
|---|---|---|
| Simulated estimator output for the demo | `demo/_internal/arrays.npz` | Your model's outputs written in the same layout (`services/scene_builder.write_scene`) |
| Depth estimation for uploads | `services/depth.py` | **`ModelDepthEstimator` is implemented** (Depth Anything V2 Small via `transformers`): `pip install -r requirements-model.txt`, set `DEPTH_BACKEND=model`, restart. Swap the model with `DEPTH_MODEL_ID`, or add your own class behind the same `DepthEstimator` interface. The default `heuristic` is only a placeholder |
| Scale calibration | `Scene.calibrate` (affine `a*rel+b`) | Add reference-DEM alignment or a per-region model; keep the `calibration` dict shape |
| Building detection for uploads (none) | `scene.buildings_raw` | Detector returning footprints + `rel_ground`/`rel_roof` (see `gamus._buildings` for a threshold-based example) |
| Assistant / captions | `services/chatbot.py`, `captioning.py` | Keep the signatures; feed `analysis_facts` + `terrain.stats` to an LLM as tool-result context (`ASSISTANT_BACKEND=llm`, `LLM_API_KEY` are reserved for this) |
| News | `services/news.py` | Implement `ExternalApiProvider.fetch` (schema documented in its docstring), set `NEWS_PROVIDER=api` |
| Imagery for time series | `demo/timeseries.json` | Real dated scenes + change-detection output in the same record format |
| Demo scene itself | `demo/` | Real georeferenced imagery + DEM/GCPs via New Analysis, or replace the package contents |
| Project metadata storage | flat JSON (`scene_store.Registry`) | SQLite, then PostgreSQL/PostGIS — isolated to this one module (see "Storage" above) |

## Connecting GAMUS
Dataset: https://huggingface.co/datasets/earthflow/GAMUS (CC-BY-4.0; paper: arXiv:2305.14914, *"GAMUS: A
Geometry-aware Multi-modal Semantic Segmentation Benchmark for Remote Sensing Data"*).

**This adapter's understanding of the dataset is based on directly inspecting the actual Hugging Face
repository** (not assumed), and its layout genuinely differs from a typical RGB+DEM pairing:
- Top-level folders are `images/`, `heights/`, `classes/`, each split into `train/`, `val/`, `test/`.
- **Every modality — RGB, height, and class labels — is stored as HDF5 (`.h5`)**, not PNG/TIFF.
- Height tiles (`<TILE>_AGL.h5`) are **above-ground-level (nDSM)**, i.e. DSM minus DTM from LiDAR — not an
  absolute elevation datum. The adapter always treats them this way unless `GAMUS_HEIGHT_IS_AGL=false`.
- The dataset ships **no building footprints, no camera/calibration metadata, and no absolute elevation
  reference**. This adapter derives building footprints locally (a height threshold + connected components
  over the nDSM) and uses a synthetic placeholder base-elevation plane for the DSM/DEM split — both are
  clearly labelled as derived/synthetic in the resulting project's warnings, never presented as dataset output.
- The exact internal HDF5 dataset key inside each tile was **not independently confirmed** (no dataloader
  source was available to inspect); the adapter auto-detects it (uses the key if a file has exactly one, else
  tries a short list of likely names) and raises a clear error naming the keys actually present if detection
  fails, so you can set `GAMUS_HEIGHT_DATASET_KEY` correctly rather than silently misreading the array.

Without `GAMUS_DIR` set, the adapter builds and uses a small **synthetic** GAMUS-style sample
(`demo/gamus_sample/`) in the exact same folder/HDF5 layout, so the whole integration path — UI, API,
project pipeline — is demonstrable offline. To use the real dataset:
1. Download it, e.g. `huggingface-cli download earthflow/GAMUS --repo-type dataset --local-dir /data/gamus`.
2. Set `GAMUS_DIR=/data/gamus` (and `GAMUS_SPLIT` if you want `train`/`test` instead of the default `val`).
3. Restart the backend; tiles appear under **Datasets → GAMUS → Load**.
4. Verify `GAMUS_GSD_M` against the dataset card for the tiles you actually downloaded — GAMUS tiles are
   sub-metre aerial imagery and the exact figure may vary by city/source; `0.5` is a reasonable default, not
   a confirmed per-tile constant.

## Intentionally simulated (not real)
- **Demo depth/DSM**: procedural terrain + simulated estimator error. The accuracy dashboard's numbers for the
  demo project are a *synthetic evaluation* (simulated output vs. the generator's own ground truth), not a
  measurement of real model performance — labelled "Demo / Synthetic Evaluation" everywhere it's shown.
- **Upload processing with `DEPTH_BACKEND=heuristic` (the default)**: a brightness/texture placeholder, explicitly **not** a
  depth model. It does **not** reconstruct a scene: bright pixels simply become high ground, so a photo with sky gets a cliff along
  the sky. Set `DEPTH_BACKEND=model` for a real depth network. Neither mode detects buildings. `demo_replay` mode attaches the pre-generated demo
  products to an uploaded project instead of analysing the upload.
- **Time series**: synthetic imagery for 2023/2025/2026 over a single 2026 DSM; change records are generated
  alongside the scene, not detected from the imagery.
- **Shadows**: simulated sun illumination (real NOAA solar-position maths + real-time 3D shadow maps), not
  historical/validated shadow imagery.
- **News**: local fictional articles, labelled "Demo News Feed" throughout.
- **Assistant and captions**: deterministic, rule-based, computed from the real loaded scene's data — not an
  LLM call. Every answer discloses `generated_by` so this is never ambiguous to a caller.
- **GAMUS fallback sample**: synthetic, GAMUS-style HDF5 data, not the real dataset (see above).
- **Vertical exaggeration** in the 3D view: visualization only; no measurement or export ever uses it.
- **Coordinates**: a local tangent-plane approximation good for the ~2 km demo scene; the scene itself is a
  fictional place. Pipeline stage pacing (`PIPELINE_STEP_DELAY`) is cosmetic, not computation time.

## Getting a real depth reconstruction from your own image
```bash
cd backend
pip install torch --index-url https://download.pytorch.org/whl/cpu   # CPU-only build, much smaller than the default
pip install -r requirements-model.txt
```
Then switch the backend to the model. **Use a `backend/.env` file** (works on every OS) containing the single line `DEPTH_BACKEND=model`,
and restart `uvicorn`. (An inline `DEPTH_BACKEND=model uvicorn ...` only works in bash; in PowerShell use
`$env:DEPTH_BACKEND="model"; uvicorn app.main:app --port 8000`, in cmd `set DEPTH_BACKEND=model` on its own line first.)
The first upload downloads ~100 MB of weights from huggingface.co. Confirm it took effect: the status bar at the bottom of the
workspace should read **Mode: model** (not `heuristic`), and the amber "Placeholder surface" banner on the 3D view should be gone.
`GET /api/capabilities` shows `depth_estimation.ready` so you can confirm the model is active before uploading. What to expect:
- The model returns **relative** depth. Metres appear only after you add GCPs and Recalibrate; until then the scale is an assumption.
- It works best on **top-down (nadir) imagery**, where "closer to the camera" means "higher". On an oblique or street-level photo the
  result is a camera-space depth relief, not terrain over a map: useful to look at, not a survey surface.
- **This path was not run in the build environment** (no network access to download weights). The code around the network is covered
  by tests with a stub network; the network's output quality on your images is not verified. Check the result visually first.

## Known limitations
- 3D rendering is verified structurally (React Three Fiber scene-graph tests mounting the real reconciler,
  geometry correctness against real backend data, type-check, production build) but has not been visually
  inspected in a GPU browser from this build environment — open the 3D view once and check shadow bias, label
  density and camera framing on your machine.
- "High" mesh resolution (512²) with shadows needs a reasonably capable GPU; use Medium on integrated graphics.
- Uploaded GeoTIFFs: the first 3 bands (or 1 band, repeated) are stretched to 8-bit for display; non-square
  images are centre-cropped; the working scene is resampled to 1024 px regardless of source resolution.
- Projects/GCPs/measurements persist under `backend/app/data/` (gitignored); Settings → Reset restores a
  project's shipped/initial state.
- Storage is filesystem + JSON, not SQLite/PostgreSQL yet — see "Storage" above for the documented upgrade path.
- `/api/projects/{id}/gcps/{gcp_id}` (`PUT`) only toggles enabled/disabled; a GCP's coordinates and elevation
  are immutable after creation (delete and re-add to change them) so the calibration fit's audit trail — which
  GCP contributed which residual — stays honest rather than silently rewritten.
- The GAMUS adapter's HDF5 dataset-key auto-detection and the `GAMUS_GSD_M` default are best-effort against a
  dataset that could not be downloaded and byte-inspected from this environment; verify both against files you
  actually download (see "Connecting GAMUS").
