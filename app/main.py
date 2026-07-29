from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
import asyncio
from contextlib import suppress

from fastapi import FastAPI
from fastapi import Depends
from starlette.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.db.session import init_db, seed_bootstrap_api_keys, seed_provider_credentials, seed_provider_rates
from app.management_security import enforce_management_rate_limit
from app.middleware import RequestBodyLimitMiddleware, RequestLogMiddleware, SecurityHeadersMiddleware
from app.redis_client import close_redis_client
from app.services.retention import retention_worker
from app.routes import (
    admin,
    completions,
    customer_dashboard,
    health,
    metrics,
    models,
    saas_alerts,
    saas_auth,
    saas_billing,
    saas_enterprise,
    saas_management,
    saas_observability,
    saas_routing,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    await init_db()
    await seed_bootstrap_api_keys()
    await seed_provider_rates()
    await seed_provider_credentials()
    cleanup_task = asyncio.create_task(retention_worker())
    yield
    cleanup_task.cancel()
    with suppress(asyncio.CancelledError):
        await cleanup_task
    await close_redis_client()


settings = get_settings()

app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(RequestBodyLimitMiddleware)
app.add_middleware(RequestLogMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "X-Request-ID", "Authorization"],
)
app.include_router(health.router)
app.include_router(models.router)
app.include_router(completions.router)
app.include_router(admin.router)
app.include_router(metrics.router)
app.include_router(saas_auth.router)
management_dependencies = [Depends(enforce_management_rate_limit)]
app.include_router(saas_alerts.router, dependencies=management_dependencies)
app.include_router(saas_billing.router, dependencies=management_dependencies)
app.include_router(saas_enterprise.router, dependencies=management_dependencies)
app.include_router(saas_management.router, dependencies=management_dependencies)
app.include_router(saas_observability.router, dependencies=management_dependencies)
app.include_router(saas_routing.router, dependencies=management_dependencies)
app.include_router(customer_dashboard.router, dependencies=management_dependencies)
