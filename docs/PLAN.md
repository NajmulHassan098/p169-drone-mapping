# P169 Project Plan: Drone Mapping and Photogrammetry

**Project:** A Low-Cost Cloud Platform for Local Government (Final Year Project, HITEC University, Taxila)  
**Team:** 3 Computer Engineering students  
**Timeline:** December 2026 → Working prototype by **April 2027** → Thesis complete by **June 2027**  
**Status:** Planning only (awaiting team approval before Phase 1)

> [!IMPORTANT]
> **Document Disagreements Found (Kickoff Audit)**
> 1. **`AGENTS.md` location and filename:** The setup instructions expect `AGENTS.md` in the repository root. Currently it exists as `docs/AGENTS.md.txt` inside `docs/`. No file was moved or renamed yet.
> 2. **Missing synopsis and slides:** Only `docs/AGENTS.md.txt` exists in `docs/`. No synopsis or slide deck was found to cross-check against `AGENTS.md`. Once you add them, we should re-check for scope or stack conflicts (`AGENTS.md` wins if they disagree).
> 3. **Minor dataset metadata discrepancy:** `OpenDroneMap/ODMdata` lists `brighton_beach` as 18 images / 62 MB. The actual GitHub repo contains 18 input drone photos in `images/` plus `brighton_beach.jpg`, `dsm.tif`, and `model.laz` (total repo size ~79.5 MB). `odm_data_helenenschacht` README states 2,553 MB; total GitHub blob size is 2,452.7 MB.

---

## 1. Machine Check & Realistic Processing Capacity

Checked on **2026-12-22** on this workstation:

| Component | Measured Value | Notes |
| --- | --- | --- |
| **OS** | Windows 10 Pro 10.0.19045 (Build 19045), 64-bit | |
| **CPU** | Intel Core i7-4600U @ 2.10 GHz (2 cores, 4 logical) | 2013–2014 dual-core mobile CPU |
| **RAM** | **3.9 GB total** (0.41 GB free at check time) | Below practical Docker + ODM floor |
| **Disk (C:)** | 77.34 GB free / 119.2 GB total | Enough for small/medium runs, tight for multiple large runs |
| **GPU** | Intel HD Graphics Family (1 GB adapter RAM) | No NVIDIA / CUDA (ODM CPU pipeline is standard anyway) |
| **Docker** | Not installed | |
| **Python / py** | Not installed (Windows Store alias stub only) | |
| **Node / npm** | Not installed | |
| **Git** | Not installed | |
| **WSL** | `wsl.exe` present, no distro / not configured | |

### What size of image set can this machine realistically process?
- **Honest answer: None reliably on this exact machine with Docker Desktop.**
  - ODM's official documentation lists **4 GB RAM as the bare minimum** (and recommends **16 GB RAM** for a few hundred images, 32 GB for 500 images).
  - Windows 10 alone uses ~2–3 GB of RAM (3.49 GB was already in use during the check). Running WSL2 + Docker Desktop + NodeODM + PostgreSQL/PostGIS + Redis + Python worker + Vite on 3.9 GB RAM will thrash swap or fail with out-of-memory (OOM) errors even on 18 images.
- **What you need instead (pick one before Phase 1):**
  - **Option A (Recommended, lowest cost):** A teammate's laptop/PC with **16 GB+ RAM** (8 GB bare minimum for `brighton_beach` only), 4+ CPU cores, and 50+ GB free SSD space, OR a university lab Linux/Windows machine.
  - **Option B:** A temporary cloud VM (e.g., 4 vCPU, 16 GB RAM, 80 GB disk, Linux) purely for running NodeODM / Docker Compose during Phase 1–5 (costs must be approved by supervisor first per `AGENTS.md`).
  - **Option C (Hybrid):** Develop backend/frontend code locally here (after installing Git, Python, Node), while running NodeODM on a stronger teammate/lab machine or remote VM reachable over the network through the single adapter interface.

---

## 2. Architecture

Per `AGENTS.md`, the platform keeps four responsibilities strictly separate:
1. **Dataset Handling** — project creation, chunked upload, content inspection, EXIF/GPS validation, deduplication.
2. **Reconstruction** — background job orchestration + one swappable `ReconstructionEngine` adapter calling NodeODM via PyODM (with Redis queue).
3. **Output Storage** — one `StorageBackend` interface (local disk now, S3/GCS/MinIO later) enforcing one folder per project (`inputs/`, `outputs/`, `logs/`, `report/`).
4. **Inspection** — COG raster serving, point cloud serving, 2D Leaflet viewer, 3D web point cloud viewer, measurements, contours, and PDF report generation.

```mermaid
flowchart LR
    User["Non-expert User (Browser)"] --> FE["React + TypeScript + Vite<br/>Leaflet 2D & 3D Point Cloud"]
    FE -->|REST API / Chunked Upload| API["FastAPI Backend"]

    subgraph Core["Separated Platform Modules"]
        DH["1. Dataset Handling<br/>(Upload, Content Check, EXIF/GPS Validation)"]
        OS["3. Output Storage Interface<br/>(Local Disk: inputs/ outputs/ logs/ report/)"]
        IN["4. Inspection & Export<br/>(GDAL/PDAL, COG Tiles, Contours, PDF Report)"]
    end

    API --> DH
    API --> IN
    API --> DB[("PostgreSQL + PostGIS")]
    API --> Q[("Redis Job Queue")]

    Q --> W["Python Worker<br/>(Reconciliation & Retry)"]
    W --> DB
    W --> OS
    W --> AD["2. ReconstructionEngine Adapter<br/>(PyODM Implementation)"]
    AD -->|HTTP API| NODM["NodeODM Container<br/>(AGPL-3.0)"]
    NODM -.->|Optional later swap| ALT["Other Engine / Remote NodeODM"]
    DH --> OS
    IN --> OS
```

### Key Stack (Matches `AGENTS.md` Default)
- **Backend:** Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic
- **Jobs:** Redis + Python worker (RQ or Celery — recommend **RQ** for simplicity, easy state inspection, and easy student defense; confirm in open questions)
- **Engine:** NodeODM in Docker (`opendronemap/nodeodm`), called via PyODM. WebODM is deployed separately in Phase 5 strictly as a comparison baseline.
- **Database:** PostgreSQL + PostGIS
- **Geospatial:** GDAL (`gdalinfo`, `gdalwarp`, `gdal_translate` for Cloud Optimized GeoTIFF, `gdal_contour` for contours), PDAL (`pdal info` / LAZ inspection), pyproj/shapely for projected CRS measurements
- **Frontend:** React + TypeScript + Vite, Leaflet (2D map + measurements + contours), Potree / Three.js-based web viewer (or COPC + established web viewer) for 3D point cloud — pick final viewer after testing a real LAZ/COPC export in Phase 1
- **Packaging:** Docker Compose (one command to start the full stack)
- **Testing:** pytest (unit + integration), Playwright (end-to-end browser journey)

### Storage Layout (Per Project)
```text
data/projects/{project_id}/
├── inputs/
│   ├── chunks/           # Temporary chunked upload staging (cleaned after assembly)
│   └── images/           # Verified, sanitised JPG/TIFF images
├── outputs/
│   ├── raw/              # Direct outputs fetched from NodeODM (verified against running instance)
│   ├── cog/              # Cloud Optimized GeoTIFFs (orthomosaic, DSM, DTM)
│   ├── pointcloud/       # LAZ/LAS + web-ready tiled/COPC derivative if needed
│   └── contours/         # GeoJSON / Shapefile contours (source DTM or DSM labelled)
├── logs/
│   ├── validation.json   # Dataset validation report
│   └── job_{job_id}.log  # Timestamped worker + NodeODM task log
└── report/
    └── report_{job_id}.pdf
```

### Proposed Repository Structure
```text
p169-drone-mapping/
├── AGENTS.md                 # Project rules (moved from docs/AGENTS.md.txt after approval)
├── .env.example              # Config template (no secrets committed)
├── docker-compose.yml        # One-command startup (api, worker, redis, db, nodeodm, web)
├── README.md
├── docs/
│   ├── PLAN.md               # This plan
│   ├── BASELINE.md           # Phase 1 measurements
│   ├── DECISIONS.md          # Key engineering choices in plain English
│   ├── LICENSES.md           # Every dependency & dataset licence
│   ├── EVALUATION.md         # Phase 5 real measurements vs WebODM
│   └── USER_GUIDE.md         # Phase 6 end-user guide & demo script
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── alembic/              # Database migrations
│   ├── app/
│   │   ├── main.py           # FastAPI app entry
│   │   ├── config.py         # Pydantic settings
│   │   ├── db/               # SQLAlchemy models, session
│   │   ├── dataset/          # Module 1: upload, validation, EXIF/GPS, hashing
│   │   ├── reconstruction/   # Module 2: adapter interface, NodeODM/PyODM adapter, options
│   │   ├── storage/          # Module 3: StorageBackend interface + LocalStorage
│   │   ├── inspection/       # Module 4: GDAL/PDAL, COG, contours, measurements, PDF report
│   │   ├── worker/           # Redis queue worker + startup crash recovery
│   │   └── api/              # FastAPI routers & Pydantic schemas
│   └── tests/                # pytest suite + tiny synthetic/fixture test files
├── frontend/
│   ├── Dockerfile
│   ├── package.json
│   ├── src/
│   │   ├── api/              # Typed API client
│   │   ├── components/       # Sidebar, Uploader, StatusBadge, MapViewer, PointCloudViewer
│   │   ├── pages/            # Projects, NewProject, ProcessingStatus, Results, Downloads
│   │   └── utils/            # Error formatting, CRS/unit helpers
│   └── e2e/                  # Playwright end-to-end tests
└── scripts/
    ├── phase1_baseline.py    # Standalone PyODM baseline runner
    └── eval_benchmark.py     # Phase 5 repeated benchmark & CSV generator
```

---

## 3. Data Model

```mermaid
erDiagram
    USERS ||--o{ PROJECTS : owns
    PROJECTS ||--o{ UPLOADED_FILES : contains
    PROJECTS ||--o{ VALIDATION_RUNS : validated_by
    PROJECTS ||--o{ JOBS : runs
    JOBS ||--o{ JOB_LOGS : records
    JOBS ||--o{ OUTPUTS : produces
    PROJECTS ||--o{ MEASUREMENTS : has
    PROJECTS ||--o{ CONTOUR_EXPORTS : has

    USERS {
        uuid id PK
        string email UK
        string password_hash
        string role
        timestamp created_at
    }
    PROJECTS {
        uuid id PK
        uuid owner_id FK "nullable until auth enabled"
        string name
        string location_label
        string requested_crs "default: auto"
        string resolved_crs "detected projected CRS, nullable"
        boolean scale_known "false if no GPS/GCP"
        geometry footprint "PostGIS Polygon, EPSG:4326, nullable"
        string status "draft|validated|processing|complete|failed"
        timestamp created_at
        timestamp updated_at
    }
    UPLOADED_FILES {
        uuid id PK
        uuid project_id FK
        string original_name
        string stored_name "sanitised"
        string sha256
        string mime_detected "from magic bytes"
        bigint size_bytes
        int width_px
        int height_px
        float gps_lat "nullable"
        float gps_lon "nullable"
        float gps_alt "nullable"
        string camera_make_model "nullable"
        boolean is_valid
        boolean is_duplicate
        string validation_error "plain English, nullable"
        timestamp uploaded_at
    }
    VALIDATION_RUNS {
        uuid id PK
        uuid project_id FK
        int total_files
        int valid_images
        int corrupt_count
        int duplicate_count
        int gps_present_count
        string detected_epsg "nullable"
        jsonb issues_summary
        timestamp created_at
    }
    JOBS {
        uuid id PK
        uuid project_id FK
        string engine_name "nodeodm"
        string engine_task_id "NodeODM UUID"
        string state "queued|running|complete|failed|cancelled"
        int progress_pct "0-100"
        jsonb requested_outputs "orthomosaic,dsm,dtm,pointcloud,mesh"
        jsonb engine_options "verified ODM options"
        timestamp started_at
        timestamp ended_at
        int input_image_count
        int registered_image_count "nullable"
        float peak_ram_mb "measured, nullable"
        float disk_used_mb "measured, nullable"
        text error_message "nullable"
        int attempt_number
        timestamp created_at
    }
    JOB_LOGS {
        bigserial id PK
        uuid job_id FK
        string level "info|warn|error"
        string source "worker|engine"
        text message
        timestamp created_at
    }
    OUTPUTS {
        uuid id PK
        uuid project_id FK
        uuid job_id FK
        string output_type "orthomosaic|dsm|dtm|pointcloud|mesh|report|contours"
        string format "cog_tif|tif|laz|las|glb|obj|pdf|geojson|shp_zip"
        string storage_key
        bigint size_bytes
        string crs "nullable"
        jsonb metadata "bounds, resolution, min/max elevation, etc."
        boolean available
        string unavailable_reason "plain English if missing"
        timestamp created_at
    }
    MEASUREMENTS {
        uuid id PK
        uuid project_id FK
        uuid job_id FK
        string kind "distance|area"
        string label
        geometry geom_wgs84 "LineString or Polygon, EPSG:4326"
        string calc_crs "projected EPSG used"
        float value_m_or_m2
        timestamp created_at
    }
    CONTOUR_EXPORTS {
        uuid id PK
        uuid project_id FK
        uuid job_id FK
        string source_surface "dtm|dsm"
        float interval_m
        string format "geojson|shp_zip"
        string storage_key
        string crs
        timestamp created_at
    }
```

> **Note on `USERS`:** Simple login with per-user projects is listed as **Should have** in `AGENTS.md`. Keeping `owner_id` nullable in Phase 2 avoids blocking core pipeline testing, while making Phase 4/6 auth straightforward without rewriting tables.

---

## 4. API Endpoints

Base path: `/api/v1`

| Group | Method | Endpoint | Purpose |
| --- | --- | --- | --- |
| **Health** | `GET` | `/health` | Service, DB, Redis, and NodeODM connectivity check |
| **Projects** | `POST` | `/projects` | Create project (name, location, optional CRS) |
| | `GET` | `/projects` | List projects with latest status & summary counts |
| | `GET` | `/projects/{id}` | Project details, resolved CRS, `scale_known`, latest job |
| | `DELETE` | `/projects/{id}` | Delete project and its files (requires explicit confirmation in UI) |
| **Uploads** | `POST` | `/projects/{id}/uploads/init` | Start chunked/resumable upload session (returns `upload_id`, chunk size) |
| | `PUT` | `/projects/{id}/uploads/{upload_id}/chunks/{index}` | Upload one chunk (idempotent, size-limited) |
| | `POST` | `/projects/{id}/uploads/{upload_id}/complete` | Assemble chunks, verify checksum, inspect magic bytes |
| | `GET` | `/projects/{id}/files` | List uploaded files with validation status & plain-English issues |
| | `DELETE` | `/projects/{id}/files/{file_id}` | Remove a bad/duplicate file so user can re-upload |
| **Validation** | `POST` | `/projects/{id}/validate` | Run validation (type, corruption, duplicates, count, resolution, EXIF GPS/camera) |
| | `GET` | `/projects/{id}/validation` | Fetch latest validation summary |
| **Jobs** | `POST` | `/projects/{id}/jobs` | Queue a processing job (selected outputs + collapsed advanced options) |
| | `GET` | `/projects/{id}/jobs` | List job runs & history for a project |
| | `GET` | `/jobs/{job_id}` | Job state, progress %, registered images, resource metrics, error |
| | `GET` | `/jobs/{job_id}/logs` | Paginated/streamed logs (`after_id` cursor) |
| | `POST` | `/jobs/{job_id}/cancel` | Request cancellation in worker + NodeODM |
| | `POST` | `/jobs/{job_id}/retry` | Create a retry attempt referencing the same validated dataset |
| **Outputs & Maps** | `GET` | `/projects/{id}/outputs` | List outputs produced (and any unavailable outputs with reason) |
| | `GET` | `/outputs/{output_id}/download` | Stream file download (`Content-Disposition: attachment`) |
| | `GET` | `/outputs/{output_id}/tiles/{z}/{x}/{y}.png` | Raster tile preview from COG (orthomosaic, shaded/colourized DSM/DTM) |
| | `GET` | `/outputs/{output_id}/info` | Bounds, min/max elevation, CRS, legend stops |
| **Measurements** | `POST` | `/projects/{id}/measurements` | Compute & save distance/area in a projected CRS (409 if `scale_known=false`) |
| | `GET` | `/projects/{id}/measurements` | List saved measurements |
| | `DELETE` | `/projects/{id}/measurements/{m_id}` | Delete a measurement |
| **Contours** | `POST` | `/projects/{id}/contours` | Generate contours from DTM (or DSM, explicitly labelled) |
| | `GET` | `/projects/{id}/contours` | List contour layers / exports |
| **Reports** | `POST` | `/projects/{id}/reports` | Generate PDF project report for latest/specified job |
| | `GET` | `/projects/{id}/reports/{report_id}/download` | Download PDF report |
| **Auth (Should-have)** | `POST` | `/auth/register`, `/auth/login`, `/auth/logout` | Session/JWT auth once enabled |

---

## 5. User Screens

Clean dashboard layout with a **dark blue sidebar**, plain-English copy, sensible defaults, collapsed advanced settings, and **one primary action button** ("Start Processing"). Every screen includes **loading**, **empty**, and **error** states in plain English.

1. **Projects List**
   - Cards/table: project name, location, image count, latest job state badge, date, quick open button.
   - Empty state explains how to start a first mapping project.
2. **New Project**
   - Form: Project Name, Location label, CRS (default: `Auto from photo GPS`).
   - Drag-and-drop chunked uploader for JPG/TIFF with live upload progress, pause/retry on failed chunks, and per-file validation pills (valid, corrupt, duplicate, missing GPS, low resolution) with plain-English explanations and a remove/re-upload action.
   - Output checkboxes (`Orthomosaic`, `DSM`, `DTM`, `Point Cloud`, `Textured Mesh`).
   - Collapsed **Advanced Settings** section (verified NodeODM presets/options only).
   - Single **"Start Processing"** button (disabled with plain-English reason if dataset has blocking errors).
3. **Processing Status**
   - Clear stage/progress bar (`Queued → Uploading to Engine → Running → Post-processing Outputs → Complete`), elapsed time, registered images (once reported), live log viewer (expandable), **Cancel** and **Retry** buttons.
   - Honest state messages when a worker or engine restarts ("Reconnecting to processing job...").
4. **Results**
   - **2D Map (Leaflet):** Layer toggles (Orthomosaic, DSM, DTM, Contours), opacity slider, elevation colour legend, scale bar.
   - **Measurement Tools:** Distance and area drawing (disabled with explanation if scale is unknown). Always displays the projected CRS used.
   - **Contour Panel:** Choose source surface (`DTM` recommended, or `DSM` clearly labelled as including buildings/trees), interval in metres, Generate & Export (GeoJSON / Shapefile zip).
   - **3D Point Cloud Viewer:** Interactive orbit/zoom/pan view of the reconstructed point cloud.
   - Notice banner for any output that could not be produced (e.g., no GPS → georeferenced orthomosaic unavailable, with reason).
5. **Downloads & Report**
   - Table of every output (GeoTIFF/COG, LAZ/LAS, Mesh, Contours GeoJSON/Shapefile, PDF Report) with file size, CRS, and download button.
   - One-click **Generate PDF Report** containing project details, dataset summary, settings, processing time, measured resource use, map images, outputs list, measurements, and limitations.

---

## 6. Phase Plan & Acceptance Tests (Dec 2026 → Jun 2027)

Each phase stops at completion for team verification before starting the next.

| Phase | Target Window | Deliverables | Acceptance Tests |
| --- | --- | --- | --- |
| **Phase 1: Baseline** | Late Dec 2026 – Early Jan 2027 | Run NodeODM in Docker (on capable host). Python script using PyODM processes smallest approved dataset (`brighton_beach`) **twice**. Request orthomosaic, DSM, DTM, point cloud. Record settings, runtime, peak RAM, disk use, registered images, output files, and errors in `docs/BASELINE.md`. Create `docs/LICENSES.md` and `docs/DECISIONS.md` starters. | 1. Both runs complete via PyODM.<br/>2. `gdalinfo` / `pdal info` confirm outputs are valid and georeferenced with expected CRS.<br/>3. Manual QGIS inspection steps documented and checked.<br/>4. Run-to-run differences recorded honestly. No web UI built. |
| **Phase 2: Backend** | Jan 2027 | FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL/PostGIS, Redis + worker, `StorageBackend` (local), `ReconstructionEngine` adapter (PyODM), chunked upload, content/EXIF validation, logs, cancel/retry, crash recovery, downloads. | 1. `pytest` passes including corrupt file, fake extension, missing GPS, too few images, duplicate image, engine offline/failure, and cancel/retry.<br/>2. Restarting worker or NodeODM during a job reconciles state cleanly without losing outputs.<br/>3. One full run executed through the API on a real dataset. |
| **Phase 3: Web Dashboard** | Feb 2027 | React + TypeScript + Vite dashboard with dark blue sidebar: Projects list, New Project (drag-and-drop, output checkboxes, single "Start Processing" button), Processing status, Results (2D Leaflet + layer toggles + legend + 3D point cloud), Downloads. | 1. Loading, empty, and error states exist in plain English on every screen.<br/>2. Full journey passes in browser and with Playwright against a real backend run.<br/>3. Real screenshots captured (no mocked/fake outputs). |
| **Phase 4: Measurements, Contours & Report** | Late Feb – Mid Mar 2027 | Distance & area measurement in projected CRS (disabled when scale unknown), contour generation/export (GeoJSON & Shapefile zip, DTM/DSM labelled), PDF project report. *(Should-have login if schedule allows.)* | 1. Measurement math unit-tested against known geometric shapes in projected CRS (matches expected within tolerance).<br/>2. Raw lat/lon degree computation is never used.<br/>3. Contours load cleanly in QGIS.<br/>4. PDF contains every required section with real run data and states limitations. |
| **Phase 5: Evaluation** | Late Mar – Early Apr 2027 | Automated scripts running approved datasets ≥2× each, outputting CSV tables (success/fail, registered images, outputs, runtime, peak RAM, storage, repeatability). Compare against WebODM baseline using same data & settings. Human usability test sheet. `docs/EVALUATION.md` using measured values only. | 1. Every number in `EVALUATION.md` traces directly to a CSV/log from a real run; unmeasured items clearly marked.<br/>2. Accuracy reported ONLY using verified reference data (e.g., `helenenschacht` checkpoints) with method, CRS, and error; otherwise explicitly marked "not evaluated". |
| **Phase 6: Hardening & Handover** | Apr 2027 *(buffer to Jun for thesis)* | Security & bug review, one-command `docker compose up`, `.env.example`, README, user guide, demo script, limitations list, pre-processed demo project clearly labelled as pre-processed, real current hosting cost options (no deployment without approval). | 1. Fresh clone starts with one Docker Compose command.<br/>2. Security checks pass (magic-byte check, path sanitisation, upload limits, no committed secrets, per-user isolation if login enabled).<br/>3. `docs/LICENSES.md` complete (incl. AGPL-3.0 notes). |

---

## 7. Main Technical Risks & Mitigations

| Risk | Impact | Likelihood | Mitigation |
| --- | --- | --- | --- |
| **Insufficient dev machine RAM (3.9 GB)** | Cannot run Docker/NodeODM locally; OOM crashes | **Certain** on current laptop | Use a teammate/lab machine with 16+ GB RAM or an approved cloud VM for NodeODM/Docker runs before Phase 1. |
| **Long / failing NodeODM runs on larger datasets** | Demo timeouts, stalled queue, worker OOM | High | Run everything async via Redis worker; measure peak RAM/disk per run; enforce documented max image limit per host; prepare a pre-processed demo project labelled honestly. |
| **Wrong ODM option names or output paths** | Silent defaults or missing files | Medium | Query `/options` and inspect real task output zip directly against the running NodeODM container in Phase 1; never hardcode from memory. |
| **Large upload drops / browser memory spikes** | Failed uploads for 100+ high-res JPGs | Medium | Implement chunked/resumable uploads with per-chunk checksums and server-side streaming assembly. |
| **Misleading measurements or unprojected CRS** | Wrong distances/areas, failed academic defense | High if careless | Always detect/resolve a projected CRS (e.g., appropriate UTM zone); unit-test against known shapes; disable measurement when `scale_known=false`. |
| **Noisy or insufficient accuracy reference data** | Overclaiming survey accuracy | Medium | Audit each dataset's GCPs first (only `helenenschacht` documents survey instrument/precision). Clearly distinguish GCPs used for alignment vs held-out checkpoints. |
| **3D point cloud too heavy for browser** | Slow/crashed Results page | Medium | Generate web-friendly decimated/tiled output (e.g., COPC or Potree octree) while keeping full LAZ/LAS for download. Test with real Phase 1 output. |
| **AGPL-3.0 compliance confusion** | Licensing issue at submission | Low–Medium | Keep NodeODM/ODM isolated as a separate Docker service via HTTP API; document AGPL-3.0 obligations and every library/dataset licence in `docs/LICENSES.md`. |
| **Worker / engine restart loses job state** | Stuck "running" jobs forever | Medium | Persist `engine_task_id` immediately upon submission; on worker startup, reconcile any `running` jobs against NodeODM status API before accepting new jobs. |
| **Windows path / Docker volume / line-ending bugs** | Setup failures for teammates | Medium | Standardise on Linux containers in Docker Compose, `.gitattributes` for LF endings, and relative paths inside the `StorageBackend`. |

---

## 8. Proposed Public Datasets (Verified from GitHub Source Pages)

All three verified directly via GitHub API and repo files on **2026-12-22**:

| Tier | Dataset & Source Link | Input Images | Repo Size | EXIF GPS | GCP / Reference Data | Licence | Usable for Accuracy Checks? |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Small** | [`OpenDroneMap/drone_dataset_brighton_beach`](https://github.com/OpenDroneMap/drone_dataset_brighton_beach) | 18 JPG (`images/DJI_0018.JPG`–`0035.JPG`) | ~79.5 MB total (`ODMdata` lists ~62 MB for images) | Yes | None (repo contains `dsm.tif` & `model.laz` sample outputs, not survey truth) | **BSD-2-Clause** | **No** — no independent surveyed ground control or checkpoints. Use for smoke tests, baseline & UI demos. |
| **Medium** | [`OpenDroneMap/odm_data_bellus`](https://github.com/OpenDroneMap/odm_data_bellus) | 122 JPG | ~717.8 MB | Yes | `gcp_list.txt` (4 points, `WGS84 UTM 17N`, 1 image per point; survey method/precision **not stated**) | **CC0-1.0** (`license.txt`) | **Limited / No for formal claims** — only 4 single-image observations with no documented survey precision. Good for scale, DTM/DSM, and repeatable runtime testing. |
| **Larger** | [`OpenDroneMap/odm_data_helenenschacht`](https://github.com/OpenDroneMap/odm_data_helenenschacht) | 176 JPG (20 MP, 5472×3648, Autel Evo II Pro RTK, nadir) | ~2,452.7 MB (README states 2,553 MB) — **> 2 GB, needs approval to download** | Yes (+ RTK `.obs`/`.mrk`) | `GCP/gcp_list.txt` (`EPSG:4326`) & CSV: **5 surveyed GCPs** across 7 images each (35 observations). README states surveyed with **Emlid Reach RS2 via NTRIP, est. 1–2 cm precision**. | **GPL-3.0** | **Yes (best of the 3, with caveats)** — can evaluate EXIF-only error against all 5 NTRIP-surveyed points as checkpoints (or hold out points). Only 5 points, so report RMSE/MAE honestly with small-sample caveat. |

*Optional edge-case fixture (not counted in the 3 above):* [`OpenDroneMap/odm_data_copr`](https://github.com/OpenDroneMap/odm_data_copr) (41 images, ~171.8 MB, **no EXIF GPS**, has GCP file) can be used later if we want a real no-GPS dataset test, or we can strip EXIF from a copy of `brighton_beach` for pytest.

---

## 9. Open Questions That Would Change the Design

1. **Where will Docker / NodeODM actually run?** This machine has 3.9 GB RAM and no Docker/Python/Node/Git. Do you have access to a teammate/lab machine with **16 GB+ RAM**, or should we plan a remote NodeODM host (e.g., university server or approved cloud VM)?
2. **Download & use of `helenenschacht` (>2 GB):** Do you approve downloading `odm_data_helenenschacht` (~2.45 GB) later for Phase 5 (on the capable host), or should we swap the "larger" tier for a smaller <2 GB dataset (e.g., `odm_data_aukerman`, 77 images, 543 MB, CC0-1.0, no GCPs)?
3. **Should we include simple login (`Should have`) in Phase 4/6, or keep it single-tenant for the April prototype?** Adding auth affects UI routing, Playwright tests, and ownership checks across all endpoints.
4. **3D point cloud viewer & job queue preference:** Are you happy with **RQ** (simpler than Celery for Redis jobs) and evaluating **Potree** vs a **Three.js/COPC** viewer in Phase 1–3 based on real output size?
5. **Can you add the synopsis/slides to `docs/` and confirm moving `docs/AGENTS.md.txt` → `AGENTS.md`?** That ensures we catch any university/supervisor requirements before locking Phase 1.
