# P169 Backend (Phase 2 Scaffold — **UNTESTED**)

> **Honesty notice:** This backend was scaffolded on a Windows 10 laptop with 3.9 GB RAM and no Python, Docker, Node, or Git installed. Nothing here has been executed or run through `pytest` or a real NodeODM dataset yet.

## Option C (Hybrid) Workflow
- Develop and run `pytest` unit tests locally once Python 3.11+ is installed (uses SQLite + `FakeEngine`, zero Docker needed for unit tests).
- Point `NODEODM_HOST`, `NODEODM_PORT`, and `NODEODM_TOKEN` in `.env` to a remote teammate/lab PC (16 GB+ RAM) running `opendronemap/nodeodm`.
- When you have a 16 GB+ RAM machine, start the full stack with `docker compose up --build`.

## Running Unit Tests (Once Python Is Installed)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest -v
```

## Starting Full Stack With Docker Compose (On 16 GB+ RAM Host)
```bash
cp .env.example .env
# Edit .env (set POSTGRES_PASSWORD and, if remote, NODEODM_HOST/PORT/TOKEN)
docker compose up --build
```
API docs will be available at `http://localhost:8000/docs`.
