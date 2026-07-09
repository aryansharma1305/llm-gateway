from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI

from app.config import get_settings
from app.db.session import init_db, seed_bootstrap_api_keys, seed_provider_credentials, seed_provider_rates
from app.middleware import RequestLogMiddleware
from app.redis_client import close_redis_client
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
    yield
    await close_redis_client()


settings = get_settings()

app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(RequestLogMiddleware)
app.include_router(health.router)
app.include_router(models.router)
app.include_router(completions.router)
app.include_router(admin.router)
app.include_router(metrics.router)
app.include_router(saas_auth.router)
app.include_router(saas_alerts.router)
app.include_router(saas_billing.router)
app.include_router(saas_enterprise.router)
app.include_router(saas_management.router)
app.include_router(saas_observability.router)
app.include_router(saas_routing.router)
app.include_router(customer_dashboard.router)
