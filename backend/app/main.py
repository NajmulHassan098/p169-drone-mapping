"""FastAPI application entrypoint for P169 backend."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router as api_router
from app.config import settings


def create_app() -> FastAPI:
    app = FastAPI(
        title="P169 Drone Mapping & Photogrammetry API",
        version="0.1.0",
        description="Phase 2 backend scaffold (untested until run in Python/Docker environment).",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router, prefix=settings.api_prefix)
    return app


app = create_app()
