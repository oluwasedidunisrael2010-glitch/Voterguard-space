import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import request_id_ctx, setup_logging
from app.database.session import SessionLocal, engine
from app.routers import (analyses, assets, audit, auth, cases, dashboard, matches, references, reports, reviews,
                         screening, security_events, settings as settings_router, sync, users)
from app.services import asset_service, bootstrap

log = logging.getLogger("voterguard")


@asynccontextmanager
async def lifespan(_: FastAPI):
    s = get_settings()
    s.validate_for_runtime()
    setup_logging(s.log_level)
    asset_service.storage_root()
    with SessionLocal() as db:
        bootstrap.run(db)
    log.info("VoterGuard started (%s)", s.environment)
    yield


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title=s.app_name, version="1.0.0", lifespan=lifespan,
                  docs_url=None if s.environment == "production" else "/docs",
                  redoc_url=None, openapi_url=None if s.environment == "production" else "/openapi.json")
    register_exception_handlers(app)
    if s.cors_origin_list:
        app.add_middleware(CORSMiddleware, allow_origins=s.cors_origin_list, allow_credentials=False,
                           allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
                           allow_headers=["Authorization", "Content-Type", "X-Client-Id", "X-Request-ID"])

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        if len(rid) > 64 or not rid.replace("-", "").replace("_", "").isalnum():
            rid = str(uuid.uuid4())
        request.state.request_id = rid
        token = request_id_ctx.set(rid)
        try:
            response = await call_next(request)
        finally:
            request_id_ctx.reset(token)
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = response.headers.get("Cache-Control", "no-store")
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    api = APIRouter(prefix="/api/v1")
    for module in (auth, users, dashboard, assets, analyses, references, screening, matches, reviews, cases, audit,
                   security_events, settings_router, reports, sync):
        api.include_router(module.router)
    app.include_router(api)

    @app.get("/health/live", tags=["health"])
    def live():
        return {"status": "ok"}

    @app.get("/health/ready", tags=["health"])
    def ready():
        checks = {}
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            checks["database"] = "ok"
        except Exception:  # noqa: BLE001
            checks["database"] = "unavailable"
        try:
            root = asset_service.storage_root()
            probe = root / ".ready"
            probe.write_text("ok")
            probe.unlink()
            checks["storage"] = "ok"
        except Exception:  # noqa: BLE001
            checks["storage"] = "unavailable"
        healthy = all(v == "ok" for v in checks.values())
        return JSONResponse({"status": "ready" if healthy else "unavailable", "checks": checks},
                            status_code=200 if healthy else 503)

    return app


app = create_app()
