# P169 Dependency & Dataset Licences

> Status: Starter inventory created 2026-12-22. Exact pinned package versions and transitive licences will be verified and updated as each phase installs dependencies.

## Photogrammetry Engine & Baseline Tools

| Component | Role | Licence | Source | Notes |
| --- | --- | --- | --- | --- |
| OpenDroneMap (ODM) | Core SfM/MVS pipeline inside NodeODM | **AGPL-3.0** | https://github.com/OpenDroneMap/ODM | Copyleft network licence; isolated as separate Docker service |
| NodeODM | REST API processing node | **AGPL-3.0** | https://github.com/OpenDroneMap/NodeODM | Called over HTTP via PyODM |
| WebODM | Phase 5 comparison baseline only | **AGPL-3.0** | https://github.com/OpenDroneMap/WebODM | Run separately for evaluation |
| PyODM | Python SDK for NodeODM | To verify on install (check `pyodm` package metadata) | https://github.com/OpenDroneMap/PyODM | |
| ReportLab | Generate downloadable PDF project reports | BSD license (package metadata; exact variant not stated) | https://www.reportlab.com/opensource/ | Installed version: 4.5.1; dependency range: `reportlab>=4.2.0,<5.0.0` |

## Public Datasets (Verified from GitHub Source Pages, 2026-12-22)

| Dataset | Tier | Licence | Source | Attribution / Notes |
| --- | --- | --- | --- | --- |
| `drone_dataset_brighton_beach` | Small (18 input JPG) | **BSD-2-Clause** | https://github.com/OpenDroneMap/drone_dataset_brighton_beach | Include copyright notice if redistributed |
| `odm_data_bellus` | Medium (122 JPG) | **CC0-1.0** | https://github.com/OpenDroneMap/odm_data_bellus | Verified in `license.txt` (Public Domain Dedication) |
| `odm_data_helenenschacht` | Larger (176 JPG, ~2.45 GB) | **GPL-3.0** | https://github.com/OpenDroneMap/odm_data_helenenschacht | >2 GB; download only on capable host with approval |
| `odm_data_copr` *(optional edge case)* | No-GPS test (41 JPG) | CC BY-SA 4.0 (per README; GitHub API reports `NOASSERTION`) | https://github.com/OpenDroneMap/odm_data_copr | Credit Michele M. Tobias & Alex Mandel if used |

## Planned Application Stack (To Verify Exact Versions & Licences in Phases 2–3)

| Component | Planned Role | Expected Licence (verify on install) |
| --- | --- | --- |
| Python, FastAPI, Pydantic, SQLAlchemy, Alembic | Backend API & ORM | PSF / MIT (verify) |
| Redis + RQ | Job queue & worker | Verify Redis version licence (BSD-3-Clause vs RSALv2/SSPLv1/AGPLv3) + RQ (BSD) |
| PostgreSQL + PostGIS | Spatial database | PostgreSQL License / GPL-2.0+ (PostGIS) |
| GDAL / PDAL / pyproj / shapely | Geospatial inspection & measurements | MIT / X11 / BSD (verify) |
| React, TypeScript, Vite, Leaflet, Playwright | Frontend & E2E tests | MIT / Apache-2.0 / BSD-2-Clause (verify) |
| 3D Point Cloud Viewer (Potree or Three.js/COPC) | Browser 3D viewer | Verify once selected after Phase 1 |
