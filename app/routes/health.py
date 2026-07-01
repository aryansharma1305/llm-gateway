from fastapi import APIRouter, HTTPException, status
from sqlalchemy import text

from app.config import get_settings
from app.db.session import AsyncSessionLocal
from app.redis_client import get_redis_client

router = APIRouter()


@router.get("/health")
async def health() -> dict[str, object]:
    dependencies = {"database": "ok", "redis": "ok"}
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("select 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from exc

    try:
        await get_redis_client().ping()
    except Exception as exc:
        if get_settings().redis_health_required:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Redis unavailable",
            ) from exc
        dependencies["redis"] = "unavailable"

    return {"status": "ok", "dependencies": dependencies}
