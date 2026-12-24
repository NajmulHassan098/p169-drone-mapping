# P169 Web Dashboard (Phase 3 Scaffold — **UNTESTED**)

> **Honesty notice:** This React + TypeScript + Vite dashboard was scaffolded on a machine without Node/npm, Docker, or a running backend. Nothing here has been built, type-checked, or run in a browser or Playwright yet.

## Screens Included
- **Projects (`/`)** — list with status badges, health notice if NodeODM is unreachable, loading/empty/error states, delete confirmation.
- **New Project (`/new`)** — project details, drag-and-drop chunked JPG/TIFF uploader with per-file validation pills & remove action, output checkboxes, collapsed Advanced Settings, and one **Start Processing** button.
- **Processing Status (`/projects/:id/processing`)** — progress bar, elapsed time, registered/input image count, worker disk/RAM metrics, live polling log box, Cancel/Retry, and reconnect banner.
- **Results (`/projects/:id/results`)** — Leaflet 2D map showing real project photo footprint (when GPS exists), layer toggles, opacity slider, unavailable-output explanations, and honest 3D Point Cloud tab (connects after Phase 1 inspects real NodeODM point cloud format).
- **Downloads (`/projects/:id/downloads`)** — real file download table + disabled Phase 4 PDF report button.

## Running Locally (Once Node 20+ Is Installed)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. API calls proxy `/api` to `http://localhost:8000` (set `VITE_API_PROXY_TARGET` to override).

## Running Playwright E2E (Once Backend Is Running)
```bash
npx playwright install chromium
npm run test:e2e
```
