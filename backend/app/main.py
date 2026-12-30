"""FastAPI application entrypoint for P169 backend."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from fastapi import HTTPException, Request

from app.api.routes import router as api_router
from app.api.auth_routes import router as auth_router
from app.config import settings


class CsrfMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.url.path.startswith("/api/"):
            header_token = request.headers.get("x-csrf-token")
            cookie_token = request.cookies.get(settings.csrf_cookie_name)
            if not header_token or not cookie_token or header_token != cookie_token:
                raise HTTPException(status_code=403, detail="Invalid CSRF token.")
        return await call_next(request)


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
    app.add_middleware(CsrfMiddleware)
    app.include_router(api_router, prefix=settings.api_prefix)
    app.include_router(auth_router, prefix=settings.api_prefix)
    return app


app = create_app()
