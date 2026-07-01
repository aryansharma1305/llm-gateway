from fastapi import APIRouter, Depends

from app.auth import get_current_api_key
from app.db.models import ApiKey
from app.services.router import ModelRouter

router = APIRouter()


def get_model_router() -> ModelRouter:
    return ModelRouter()


@router.get("/v1/models")
async def list_models(
    _: ApiKey = Depends(get_current_api_key),
    model_router: ModelRouter = Depends(get_model_router),
) -> dict[str, object]:
    return {
        "object": "list",
        "data": [
            {"id": alias, "object": "model", "owned_by": "llm-gateway"}
            for alias in model_router.list_model_aliases()
        ],
    }
