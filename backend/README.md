# P169 Backend (Phase 2 Scaffold)

> **Honesty notice:** The backend unit and API tests can run on a 3.9 GB Windows workstation using SQLite and a fake engine. Docker, PostGIS, NodeODM, real datasets, and geospatial reconstruction have not been run on this workstation.

## Option C (Hybrid) Workflow
- Develop and run `pytest` unit tests locally once Python 3.11+ is installed (uses SQLite + `FakeEngine`, zero Docker needed for unit tests).
- Point `NODEODM_HOST`, `NODEODM_PORT`, and `NODEODM_TOKEN` in `.env` to a remote teammate/lab PC (16 GB+ RAM) running `opendronemap/nodeodm`.
- When you have a 16 GB+ RAM machine, start the full stack with `docker compose up --build`.

## Running Unit Tests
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

## Gmail Password-Reset Email
The backend reads SMTP settings from the repository-root `.env` file
(`C:\Users\Admin\Desktop\ftp\.env` for this checkout). Copy `.env.example` to `.env`
if it does not exist, then set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`,
`SMTP_FROM`, `SMTP_USE_TLS`, `SMTP_TIMEOUT_SECONDS`, and `FRONTEND_BASE_URL`.
Use `smtp.gmail.com`, port `587`, and STARTTLS (`SMTP_USE_TLS=true`). Put your Gmail
App Password only in the ignored `.env` file; never add it to `.env.example`.
Restart the backend after editing `.env`. Reset links expire after
`PASSWORD_RESET_EXPIRY_MINUTES` (30 by default).
