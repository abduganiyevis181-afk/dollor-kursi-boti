"""FastAPI application factory with rate limiting, Swagger docs, Mini App & Admin mounts."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from admin.routes import admin_router
from backend.routes import router as api_router
from config import get_settings
from database.session import SessionLocal, init_db
from services.auth_service import SlidingWindowRateLimiter
from services.currency_service import sync_all_rates

BASE_DIR = Path(__file__).resolve().parent.parent
MINIAPP_DIR = BASE_DIR / "miniapp"
ADMIN_DIR = BASE_DIR / "admin"


def create_app(bot: Optional[object] = None, enable_lifespan_sync: bool = True) -> FastAPI:
    settings = get_settings()
    rate_limiter = SlidingWindowRateLimiter(
        max_requests=max(300, settings.rate_limit_per_minute),
        window_seconds=60,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):  # noqa: ARG001
        init_db()
        if enable_lifespan_sync:
            db = SessionLocal()
            try:
                await sync_all_rates(db)
            finally:
                db.close()
        yield

    app = FastAPI(
        title="UZCURRENCY API",
        description="O'zbekiston Markaziy banki rasmiy kurslari, ko'p valyutali konvertor, bildirishnomalar va Mini App API.",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )
    app.state.bot = bot

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def rate_limit_middleware(request: Request, call_next):
        if request.url.path.startswith("/api/"):
            forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
            client_ip = forwarded or (request.client.host if request.client else "unknown")
            if not rate_limiter.allow(client_ip):
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={"detail": "So'rovlar limiti oshib ketdi. Biroz kuting."},
                )
        return await call_next(request)

    app.include_router(api_router)
    app.include_router(admin_router)

    if MINIAPP_DIR.exists():
        app.mount("/miniapp", StaticFiles(directory=str(MINIAPP_DIR), html=True), name="miniapp")

    @app.get("/admin", include_in_schema=False)
    def serve_admin_panel():
        panel_path = ADMIN_DIR / "panel.html"
        if panel_path.exists():
            return FileResponse(str(panel_path))
        return JSONResponse({"detail": "Admin panel not found"}, status_code=404)

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse(url="/miniapp/")

    return app


app = create_app()
