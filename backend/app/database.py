from collections.abc import AsyncGenerator

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.config import get_settings


settings = get_settings()
client = AsyncIOMotorClient(settings.mongodb_uri)
database = client[settings.mongodb_database]


async def get_database() -> AsyncGenerator[AsyncIOMotorDatabase, None]:
    yield database


async def ping_database() -> bool:
    try:
        await database.command("ping")
    except Exception:
        return False
    return True
