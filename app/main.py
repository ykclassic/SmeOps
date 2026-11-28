import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.account import router as account_router
from app.api.auth import router as auth_router
from app.api.business import router as business_router
from app.api.health import router as health_router
from app.api.ops import router as ops_router
from app.api.retail import router as retail_router
from app.api.telegram import router as telegram_router
from app.api.whatsapp import router as whatsapp_router
from app.core.config import get_settings
from app.core.logging import configure_http_client_logging
from app.db.session import engine
from app.services.telegram_webhook import reconcile_platform_webhook_on_startup

settings = get_settings()
logging.basicConfig(level=settings.log_level)
configure_http_client_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # API startup owns webhook reconciliation, but background job consumption is
    # deliberately managed by a separate worker process. This keeps API liveness
    # independent of the worker lifecycle and avoids coupling the worker to
    # Render Free web-service spin-down.
    if settings.app_env in {"staging", "production"}:
        await reconcile_platform_webhook_on_startup()

    try:
        yield
    finally:
        await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None if settings.app_env == "production" else "/docs",
    redoc_url=None if settings.app_env == "production" else "/redoc",
    openapi_url=None if settings.app_env == "production" else "/openapi.json",
)


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), microphone=(), geolocation=()",
    )
    response.headers.setdefault("Cache-Control", "no-store")
    if settings.app_env == "production":
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains",
        )
    return response


app.include_router(health_router)
app.include_router(ops_router)
app.include_router(auth_router)
app.include_router(account_router)
app.include_router(business_router)
app.include_router(retail_router)
app.include_router(whatsapp_router)
app.include_router(telegram_router)


@app.get("/", include_in_schema=False)
async def root() -> dict[str, str]:
    return {"service": "smeops-api", "docs": "/docs"}
