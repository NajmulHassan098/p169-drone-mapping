# Project Status Audit

Audit date: 2026-12-28

This is a current audit of the Must, Should, and Could scope in `AGENTS.md`. It is not a
completion claim for the project. “Working” means the behavior was exercised and passed; it
does not mean real photogrammetry outputs were produced.

## Current runtime

- The backend was started with `backend/.venv/Scripts/python.exe`; the frontend was started
  with Vite. The API health endpoint returned HTTP 200 with database reachable, but reported
  overall status `degraded`: NodeODM at `127.0.0.1:3000` refused the connection. Redis was
  not required in the `local_thread` mode used for this run.
- `docker info --format '{{.ServerVersion}}'` failed because the Docker Desktop Linux engine
  pipe was unavailable. `gdalinfo` and `pdal` were not found on PATH.
- No real reconstruction was run. The available E2E test images are synthetic. There is also
  a local 18-JPEG set named `DJI_*.jpg`; the production image-inspection function accepted
  all 18 and found GPS and camera metadata on all 18, but the dataset's source/licence was
  not verified. It was not submitted to NodeODM.
- No positional accuracy has been evaluated.

## Must

| Feature | Status | How tested | Evidence | What is missing |
|---|---|---|---|---|
| Project creation, location, optional CRS and EXIF-based auto CRS | Partial | Created a project through the running API; current Playwright journey creates one through the UI. Unit tests inspect generated EXIF/GPS. | Live API returned `201`; E2E passed. See [main_journey.spec.ts](../frontend/e2e/main_journey.spec.ts) and [test_validation_and_uploads.py](../backend/tests/test_validation_and_uploads.py). | No full live-app validation of the 18-image local set or verified public dataset; local image provenance is unknown. |
| JPG/TIFF upload, progress, chunking or resume | Partial | Playwright uploaded three synthetic JPEGs through the application; backend tests exercised multi-chunk upload and checksum failure. | E2E passed; see [test_validation_and_uploads.py](../backend/tests/test_validation_and_uploads.py). | No TIFF, large upload, interrupted-browser/resume, or real public dataset upload was tested. |
| Input validation: file content, corruption, duplicates, count, resolution, EXIF GPS/camera; explain errors and re-upload | Partial | Pytest covered disguised PDF, corrupt JPEG, low resolution, duplicates, image minimum, GPS absence, and checksum mismatch. The production image inspector also read the local 18-JPEG set. | 18/18 local JPEGs passed the inspector and had GPS/camera tags; automated validation tests passed. | No TIFF test or live upload of the local photo set. Missing camera metadata is extracted but is not reported as a validation issue. Re-upload after each issue was not tested. |
| Background processing through NodeODM | Partial | Playwright submitted a job through the running app; the API accepted it and the worker later recorded an engine connection failure. Health check queried the configured NodeODM endpoint. | Job journey passed by reaching a real `failed` state; health was HTTP 200/degraded. NodeODM error: connection refused at `127.0.0.1:3000`. | NodeODM and Redis/RQ were not running; no successful live engine task. |
| Job states and progress | Partial | Playwright exercised the live queued-to-failed path. Pytest used a `FakeEngine` for running/complete/failure and recovery paths. | E2E passed; see [test_jobs_and_recovery.py](../backend/tests/test_jobs_and_recovery.py). | Live progress and successful terminal states from NodeODM remain unverified. Fake-engine results are not reconstruction evidence. |
| Cancel and retry | Partial | Pytest exercised queued cancellation and failed-job retry with `FakeEngine`. | Tests passed in [test_jobs_and_recovery.py](../backend/tests/test_jobs_and_recovery.py). | Could not verify cancellation or retry against a running NodeODM task. |
| Real reconstruction using NodeODM | Untested | Checked live health and attempted the application job journey; no engine was reachable. | Docker reported that the Docker Desktop Linux engine pipe was unavailable; live API reported NodeODM connection refused. | Start NodeODM on an approved capable host, verify its live options, and process a verified/licensed real dataset. |
| Orthomosaic output | Untested | Inspected output catalogue code and exercised fake output handling in tests; no real output was produced. | Candidate ODM file path is defined in [service.py](../backend/app/reconstruction/service.py); baseline record says no reconstruction was run in [BASELINE.md](./BASELINE.md). | A successful real run, verified GeoTIFF, georeferencing, and unavailable-reason behavior on a real no-GPS dataset. |
| DSM output | Untested | Same fake-output path only; no NodeODM run. | Candidate `odm_dem/dsm.tif` path in [service.py](../backend/app/reconstruction/service.py). | Verify against live NodeODM and inspect a real DSM. |
| DTM output | Untested | Same fake-output path only; no NodeODM run. | Candidate `odm_dem/dtm.tif` path in [service.py](../backend/app/reconstruction/service.py). | Verify against live NodeODM and inspect a real DTM. |
| Point cloud output | Untested | Fake LAS/LAZ catalogue path is covered by tests; no real cloud was produced. | Candidate paths in [service.py](../backend/app/reconstruction/service.py). | Verify a real LAS/LAZ output and its CRS/point content. |
| Textured mesh output | Untested | Inspected catalogue code; no real engine run. | Candidate OBJ/GLB paths in [service.py](../backend/app/reconstruction/service.py); landing page labels mesh Planned. | Verify actual NodeODM output, format, and whether it is usable/downloadable. |
| 2D results map and layer toggles | Untested | Inspected Leaflet results code; no real raster output was available to load or toggle. | [ResultsPage.tsx](../frontend/src/pages/ResultsPage.tsx) expects orthomosaic/DSM/DTM tiles. | A real georeferenced raster, available GDAL/raster tools, and a browser test of real layers. |
| 3D point-cloud viewer | Untested | Inspected viewer code; no real LAZ/LAS sample was available. | [PointCloudViewer.tsx](../frontend/src/components/PointCloudViewer.tsx) uses Three.js and the points API. | Test with a real point cloud. `laspy` availability and viewer performance were not verified; this is not yet a selected/validated established point-cloud viewer. |
| GeoTIFF downloads | Untested | Download route was exercised only with fake TIFF bytes in pytest. | Route in [routes.py](../backend/app/api/routes.py); fake-output test in [test_jobs_and_recovery.py](../backend/tests/test_jobs_and_recovery.py). | Download and open a real generated GeoTIFF. |
| LAZ/LAS downloads | Untested | Download route was exercised only with fake LAZ bytes in pytest. | Route and candidate formats in [routes.py](../backend/app/api/routes.py) and [service.py](../backend/app/reconstruction/service.py). | Download and inspect a real generated LAS/LAZ file. |
| PDF project report | Not started | Searched the backend/frontend routes and implementation for report/PDF generation; no generator or report download route was found. | Only a `report/` storage directory is defined. | Implement a PDF report using actual run data, with unavailable outputs and accuracy limitations stated. |
| Per-job run log: settings, times, image counts, registered count, peak RAM, disk, outputs, errors | Partial | Live failure generated job state/error; pytest exercised fake engine logs and saved output metadata. | Fields and log code in [models.py](../backend/app/db/models.py) and [tasks.py](../backend/app/worker/tasks.py); tests in [test_jobs_and_recovery.py](../backend/tests/test_jobs_and_recovery.py). | No successful real-engine log. `peak_ram_mb` is worker RSS, not NodeODM/container peak RAM; real registered-image/output metrics remain unverified. |

## Should

| Feature | Status | How tested | Evidence | What is missing |
|---|---|---|---|---|
| Distance measurement on the map | Not started | Checked results UI and API for measurement implementation. | No measurement interaction or endpoint found; UI only warns that real-world measurement is disabled when scale is unknown. | Add projected-CRS distance measurement and disable it when scale is unknown. |
| Area measurement on the map | Not started | Checked results UI and API for measurement implementation. | No area tool or endpoint found. | Add projected-CRS area measurement and scale checks. |
| Contour generation from DTM or clearly labelled DSM | Not started | Searched backend and frontend implementation. | No contour generation route/function; a storage subdirectory alone is not a feature. | Generate contours from real DTM/DSM and label the source. |
| Contour export as GeoJSON/Shapefile | Not started | Searched routes and export code. | No contour export endpoint or writer found. | Implement and validate GeoJSON/Shapefile output, including CRS. |
| Sign up | Working | Used the landing-page Get Started link and completed signup in the browser; separately observed the live API signup response. | UI navigated to `/projects`; live signup returned `201`; Playwright passed. | No material signup blocker found in this run. |
| Sign in | Partial | Submitted valid credentials in the browser and through the live API. | API returned `200` and `/auth/me` showed an authenticated session. Browser success navigation landed at `/`, not `/projects`. | Decide and test the desired post-signin dashboard redirect. |
| Sign out | Working | Used the responsive navigation menu in the browser; the live signout request returned `200`. Pytest checked that `/auth/me` is `401` after signout. | [test_auth.py](../backend/tests/test_auth.py); live signout returned `200`. | No material signout blocker found in this run. |
| Forgot password | Partial | Submitted the forgot form against the running app. | Generic confirmation displayed and live endpoint returned `200`. With SMTP unset, the app prints a reset URL to its server log instead of delivering email. | Configure and verify a mail provider before claiming end-user email delivery. |
| Reset password | Partial | Exercised the live reset endpoint with a valid test token inserted into the audit SQLite database; checked session invalidation and subsequent sign-in. Pytest also checked expired/reused tokens. | Reset returned `200`; old session returned `401`; new-password sign-in returned `200`; see [test_auth.py](../backend/tests/test_auth.py). | Test the full user journey from delivered forgot-password email to reset page; the audit token was seeded directly, not delivered. |
| Per-user project access control | Working | Through the running API, user A created a project; owner read returned `200`, user B read returned `404`, and user B's project list was empty. | Live API results and [test_auth.py](../backend/tests/test_auth.py). | No cross-database/PostGIS deployment test. |

## Could

| Feature | Status | How tested | Evidence | What is missing |
|---|---|---|---|---|
| Volume measurement with stated base-surface method | Not started | Searched implementation. | No volume calculation or base-surface selection found. | First complete and test Must/Should outputs; then implement and document the base surface. |
| Extra report templates | Not started | Searched implementation. | No PDF report generator or templates found. | Complete and test the standard report first. |
| Cloud deployment | Not started | Checked Docker engine availability and deployment configuration. | Compose defines a local stack, but Docker Desktop Linux engine was unavailable; no cloud provider/budget approval is recorded. | Supervisor approval of provider and budget, then a deployment plan and security review. |

## Feature counts

Counts are for the feature rows above; cross-cutting checks below are not counted as scoped
features.

| Scope | Working | Partial | Untested | Broken | Not started | Total |
|---|---:|---:|---:|---:|---:|---:|
| Must | 0 | 7 | 10 | 0 | 1 | 18 |
| Should | 3 | 3 | 0 | 0 | 4 | 10 |
| Could | 0 | 0 | 0 | 0 | 3 | 3 |

No output-dependent feature is marked Working. No feature is marked Broken because the
observed missing services prevented successful runtime tests; they did not demonstrate an
implementation failure after a reachable service was available.

## Cross-cutting AGENTS.md checks

| Requirement | Status | Current evidence and gap |
|---|---|---|
| Separate dataset handling, reconstruction, storage, and inspection | Partial | Corresponding `backend/app` modules exist. End-to-end separation is not established by the missing live engine and inspection tooling. |
| Route all engine calls through a replaceable adapter | Partial | `ReconstructionEngine`/`NodeODMEngine` and dependency provider exist; no live NodeODM call succeeded. |
| Never reconstruct inside a web request | Working | Job API returns accepted work; configured `local_thread` runs the worker separately. Playwright reached the later engine failure state. |
| One storage interface; project folders include inputs, outputs, logs, report | Working | `StorageBackend` and local implementation exist; pytest checks layout and traversal protection. |
| Verify ODM options and paths against the running NodeODM | Untested | Code queries live options and catalogs downloaded files, but no NodeODM instance was available to verify either. |
| Honest outputs/progress/metrics/screenshots | Partial | App reports engine failure and missing-GPS output reasons; all successful output evidence in tests uses `FakeEngine`, and no real reconstruction is claimed. |
| Accuracy claims backed by reference data | Working | Documentation says accuracy is not evaluated; no accuracy claim was found in the app. No reference comparison has been run. |
| Disable real-world measurements when scale is unknown; use projected CRS | Partial | CRS validation rejects geographic EPSG:4326 and UI warns when scale is unknown. Measurement tools themselves are not implemented. |
| Avoid price/savings claims; record actual compute/storage/hosting costs | Partial | No price or savings claim was found. Actual compute/hosting cost recording is absent; job storage metrics are not a cost record. |
| File content checks, safe filenames, upload limits | Partial | Magic-byte/image decoding, sanitization, size limits and tests exist. TIFF and real large-file uploads were not exercised. |
| No repository secrets; provide `.env.example` | Partial | `.env.example` exists; no root `.env` exists or is tracked. This audit did not perform a full secret scan. |
| List dependency and dataset licences | Partial | [LICENSES.md](./LICENSES.md) is explicitly a starter inventory; it does not yet verify every dependency's exact version/licence. Local image-set provenance was not verified. |
| Explain decisions in plain language and plan phases | Partial | [DECISIONS.md](./DECISIONS.md) and [PLAN.md](./PLAN.md) exist. Real baseline remains unrun; this audit adds the current evidence and next steps below. |
| Out-of-scope commitments (drone control, LiDAR, AI detection, BIM, payments, pricing, survey-grade claims) | Working | No such implemented feature or survey-grade claim was found in the inspected app. |

## Stack and packaging check

| Expected stack item | Status | Evidence and gap |
|---|---|---|
| Python, FastAPI, Pydantic, SQLAlchemy, Alembic | Partial | Present and API/tests run. Audit runtime used SQLite, not PostgreSQL/PostGIS. |
| Redis + Python worker queue | Partial | Redis/RQ code and configuration exist; this run selected `local_thread`; Redis/RQ services were not tested. |
| NodeODM in Docker via PyODM; separate WebODM baseline | Partial | PyODM adapter and Compose NodeODM service exist. Docker engine/NodeODM and WebODM baseline were not run. |
| PostgreSQL + PostGIS | Partial | Compose and migrations configure them; not started or exercised here. |
| GDAL, PDAL, COG rasters | Partial | Raster inspection/tile code exists, but `gdalinfo` and `pdal` were unavailable; COG generation was not verified. |
| React + TypeScript + Vite; Leaflet; 3D viewer | Partial | Build passed; Leaflet and a Three.js point-sample viewer exist. No real raster/cloud was tested; the established 3D viewer choice remains unvalidated. |
| Docker Compose, one-command startup | Partial | Compose file defines the local services, but Docker engine was unavailable, so the stack did not start. |
| pytest and Playwright | Working | All 24 backend tests and both Playwright tests passed in this audit. |

## Tests and build run

Commands and results from this audit:

1. Backend tests, using the project virtualenv:

   ```powershell
   Set-Location C:\Users\Admin\Desktop\ftp\backend; & '.\.venv\Scripts\python.exe' -m pytest -v
   ```

   **24 passed**, with one Starlette/httpx deprecation warning.

2. Frontend type-check and production build:

   ```powershell
   Set-Location C:\Users\Admin\Desktop\ftp\frontend; npm.cmd run build
   ```

   **Passed.** Vite warned that the minified JS chunk is about 869 KB, above its 500 KB warning threshold.

3. Playwright E2E, with the project virtualenv first on PATH so the configured backend web server used it:

   ```powershell
   $env:PATH = 'C:\Users\Admin\Desktop\ftp\backend\.venv\Scripts;' + $env:PATH; Set-Location C:\Users\Admin\Desktop\ftp\frontend; npm.cmd run test:e2e
   ```

   **2 passed.** The current E2E journey uses synthetic JPEGs and expects a failed processing job when NodeODM is unavailable; it does not prove a reconstruction.

4. Live app checks: frontend and API returned HTTP 200; API health was `degraded` because NodeODM was unreachable. Live signup returned `201`; signin, signout, forgot-password, and reset-password requests returned `200`; project creation returned `201`; owner project read returned `200`, and another user's read returned `404`. After reset, the old session returned `401` and signing in with the new password returned `200`.

5. Environment probes: `docker info --format '{{.ServerVersion}}'` failed because the Docker Desktop Linux engine pipe was missing. `gdalinfo` and `pdal` were not found. No full Docker/PostGIS/Redis/NodeODM stack or real reconstruction was run.

The browser/API audit and E2E tests used the existing `data/e2e.db` and `data/e2e_projects`
test area. Audit/E2E test accounts, a project, reset-token records, and generated synthetic
images were left there; they were not deleted.

## Top five next tasks

1. On a capable approved host, enable the Docker Linux engine and start the local services;
   verify NodeODM `/info` and `/options` before attempting a job. Do not deploy or spend cloud
   money without supervisor approval.
2. Verify the source/licence of the local 18-photo set or select an approved public dataset,
   then run a real NodeODM reconstruction and save genuine timing, progress, output, error,
   storage, and memory evidence. Report accuracy as not evaluated unless reference data is used.
3. Verify every supported ODM output against that real run; test real GeoTIFF and LAZ/LAS
   downloads, geospatial inspection, map layers, and point-cloud viewing. Record the missing
   container peak-RAM metric accurately.
4. Implement the Must PDF project report and test it from a real run, including unavailable
   outputs, actual settings/metrics, and limitations.
5. Complete Should-have projected-CRS distance/area measurements and labelled DTM/DSM
   contours with GeoJSON/Shapefile export; keep both disabled when scale is unknown.

## Manual checks

1. Open the landing page, click **Get Started**, create a unique account, and confirm the URL
   becomes `/projects` and the Projects page loads.
2. Open the navigation menu if the viewport is narrow; click **Sign Out**. Click **Sign In**,
   sign in, and observe that the current post-signin destination is `/` (landing page). Open
   `/projects` directly to confirm the authenticated project page still works.
3. From **Sign In**, open **Forgot password?**, submit the account email, and check the
   confirmation. SMTP is not configured in this audit environment, so no email delivery was
   verified; the development app prints a reset URL in its server log.
4. Create a project and upload a small, approved dataset. Check upload progress, file errors,
   duplicate handling, resolution, GPS/camera information, and the reported CRS. Do not use
   the synthetic E2E images as reconstruction evidence.
5. Click **Start Processing**. With the current environment it should show the NodeODM
   connection failure. After NodeODM is available, repeat with real data and verify the actual
   job states, logs, outputs, downloads, map layers, and 3D point cloud. Measurements and
   contours are not implemented yet.
