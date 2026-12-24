# Phase 1 Runbook (Run on a 16 GB+ RAM Host)

> **Why this file exists:** The workstation checked on 2026-12-22 has **3.9 GB total RAM** and no Docker, Python, Node, or Git. Do **not** run NodeODM there. Follow these steps on a teammate/lab machine with **16 GB+ RAM** (8 GB bare minimum for `brighton_beach` only), 4+ CPU cores, and 50+ GB free SSD space.

## 1. Start NodeODM in Docker
```bash
docker run -d --name p169-nodeodm -p 3000:3000 opendronemap/nodeodm
docker ps
```

## 2. Clone the smallest approved dataset
```bash
git clone https://github.com/OpenDroneMap/drone_dataset_brighton_beach.git data/brighton_beach
```
Input images are inside `data/brighton_beach/images/` (18 JPG files). Do **not** include `brighton_beach.jpg` in the root folder.

## 3. Create a Python venv and install PyODM
```bash
python3 -m venv .venv
source .venv/bin/activate   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -U pyodm
```

## 4. Verify live NodeODM options first
```bash
python scripts/phase1_baseline.py \
  --images-dir data/brighton_beach/images \
  --out-dir phase1_results/brighton_beach \
  --list-options-only
```
Check `phase1_results/brighton_beach/nodeodm_live_options.json` to confirm exact option names (`dsm`, `dtm`, `pc-classify`, `pc-las`, etc.).

## 5. Run the baseline twice
```bash
python scripts/phase1_baseline.py \
  --images-dir data/brighton_beach/images \
  --out-dir phase1_results/brighton_beach \
  --docker-container p169-nodeodm \
  --runs 2 \
  --options-json '{"dsm": true, "dtm": true, "pc-classify": true, "pc-las": true}'
```

## 6. Inspect outputs with GDAL and PDAL (if not auto-run by the script)
```bash
gdalinfo phase1_results/brighton_beach/run_1/assets/odm_orthophoto/odm_orthophoto.tif
gdalinfo phase1_results/brighton_beach/run_1/assets/odm_dem/dsm.tif
gdalinfo phase1_results/brighton_beach/run_1/assets/odm_dem/dtm.tif
pdal info --summary phase1_results/brighton_beach/run_1/assets/odm_georeferencing/odm_georeferenced_model.laz
```
*(Verify exact output filenames inside `run_1/assets/` — paths above are typical defaults.)*

## 7. Manual check in QGIS
1. Open **QGIS Desktop** and create a new project.
2. Load `odm_orthophoto.tif`, `dsm.tif`, and `dtm.tif` as Raster layers. Confirm the project CRS switches to a projected CRS (not `EPSG:4326`) and that all three align over the coastline/ground.
3. Add a basemap (e.g., OpenStreetMap via XYZ Tiles) and visually check horizontal alignment offset.
4. Load the point cloud (`.laz`/`.las`) and verify elevation values, coverage, and absence of obvious spikes/holes.
5. Note registered image count from `nodeodm_console.log` (or `odm_report/report.pdf` if present).

## 8. Record measured results in `docs/BASELINE.md`
Use `phase1_results/brighton_beach/baseline_combined.json` and `nodeodm_console.log` to populate `docs/BASELINE.md` with **measured values only** (never estimates), including every difference between Run 1 and Run 2.
