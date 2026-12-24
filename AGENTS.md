# P169: Drone Mapping and Photogrammetry
A Low-Cost Cloud Platform for Local Government (Final Year Project, HITEC University, Taxila)

## What we are building
A web platform where a local-government (public works / urban planning) user uploads overlapping
aerial photos and gets maps and 3D models back. We have NO drone. All testing uses public datasets.
We do not write our own SfM/MVS. OpenDroneMap (ODM) does the reconstruction. Our contribution is a
clear, repeatable, measured workflow around it.

## Users
Non-experts. Plain language, sensible defaults, one main button. Advanced settings stay collapsed.

## Scope
Must have
1. Create a project: name, location, optional coordinate system (default: auto from EXIF GPS).
2. Upload JPG/TIFF images, with progress and resumable or chunked transfer for large sets.
3. Input validation: file type, unreadable/corrupt files, duplicates, image count, resolution,
   EXIF GPS and camera data. Explain each problem and let the user re-upload.
4. Background processing through NodeODM (the engine behind WebODM) with job states
   (queued, running, failed, cancelled, complete), progress, logs, and cancel/retry.
5. Outputs where the data supports them: point cloud, orthomosaic, DSM, DTM, textured mesh.
6. Results page: 2D map with layer toggles, 3D point cloud viewer, downloads.
7. Exports: GeoTIFF, LAZ/LAS, and a PDF project report.
8. Run log per job: settings, start/end time, image count, registered images, peak RAM,
   disk use, outputs produced, errors.

Should have
- Distance and area measurement on the map
- Contour lines (from DTM, or DSM if clearly labelled), exported as GeoJSON/Shapefile
- Simple login with per-user projects

Could have (only after all of the above is tested)
- Volume measurement (state the base-surface method)
- Extra report templates
- Cloud deployment (needs supervisor approval of provider and budget first)

Out of scope
Drone control or capture, LiDAR, AI defect/crack detection, training models, BIM, payments,
pricing pages, and any claim of survey-grade accuracy.

## Default stack (propose changes in the plan, with reasons; do not switch silently)
- Backend: Python, FastAPI, Pydantic, SQLAlchemy, Alembic
- Jobs: Redis + a Python worker queue
- Engine: NodeODM in Docker, called with PyODM. WebODM is used separately as the baseline to compare against.
- Database: PostgreSQL + PostGIS
- Geospatial: GDAL, PDAL; rasters served as Cloud Optimized GeoTIFF
- Frontend: React + TypeScript + Vite; Leaflet for 2D; an established web point cloud viewer for 3D
- Packaging: Docker Compose, one command to start everything
- Tests: pytest; Playwright for the main user journey

## Architecture rules
- Keep four parts separate: dataset handling, reconstruction, output storage, inspection.
- All engine calls go through one adapter interface, so the engine can be replaced.
- Never run reconstruction inside a web request.
- File storage goes through one interface (local disk now, object storage later).
- One folder per project: inputs/, outputs/, logs/, report/.
- Verify ODM option names and output paths against the running NodeODM instance, not from memory.

## Honesty rules (these matter for our evaluation)
- Never fake outputs, progress, metrics, or screenshots. No placeholder data presented as real.
- A feature is "done" only after it ran on a real dataset. Label everything else "untested" or "planned".
- Report positional accuracy only against reliable reference data. Record the source, coordinate
  system, method, and error. Otherwise say accuracy was not evaluated.
- If an output cannot be produced (e.g. no GPS), say so in the UI and report with the reason.
- Distances, areas and elevations must use a suitable projected CRS. Never compute them in raw
  latitude/longitude degrees. Disable real-world measurement when scale is unknown.
- Do not state prices or percentage savings. Record actual compute, storage and hosting costs.

## Security and licensing
- Check file contents, not only extensions. Sanitise filenames. Limit upload size.
- Users can access only their own projects (once login exists).
- No secrets in the repository. Provide .env.example.
- ODM, NodeODM and WebODM are AGPL-3.0. List every dependency and dataset licence in docs/LICENSES.md.

## Working method
- Plan before coding. Wait for our approval of each phase plan.
- Do one phase at a time and stop at its end.
- Small commits with clear messages.
- Ask before: installing system software, spending money, deploying, deleting data,
  or downloading more than 2 GB.
- We are students and must defend this work. Explain important decisions in simple English
  in docs/DECISIONS.md.
- End each phase with: what works, what was tested and how, what failed, what is next.