from fastapi import APIRouter

from app.database import ping_database


router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    mongo_status = "connected" if await ping_database() else "unavailable"
    return {"status": "ok", "mongodb": mongo_status}
