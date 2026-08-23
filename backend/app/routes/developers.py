from fastapi import APIRouter, Depends, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.database import get_database
from app.models.developer import Developer, DeveloperCreate


router = APIRouter(prefix="/developers", tags=["developers"])


@router.post("", response_model=Developer, status_code=status.HTTP_201_CREATED)
async def create_developer(payload: DeveloperCreate, db: AsyncIOMotorDatabase = Depends(get_database)) -> Developer:
    developer = Developer(**payload.model_dump())
    await db.developers.insert_one(developer.model_dump(mode="json"))
    return developer


@router.get("", response_model=list[Developer])
async def list_developers(db: AsyncIOMotorDatabase = Depends(get_database)) -> list[Developer]:
    return [Developer(**document) async for document in db.developers.find({}, {"_id": 0})]


@router.get("/{developer_id}", response_model=Developer)
async def get_developer(developer_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> Developer:
    document = await db.developers.find_one({"developer_id": developer_id}, {"_id": 0})
    if not document:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Developer not found")
    return Developer(**document)
