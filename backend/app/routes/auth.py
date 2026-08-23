from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.database import get_database
from app.models.auth import AuthResponse, AuthUser, LoginRequest, RegisterRequest, StoredUser
from app.models.developer import Developer
from app.services.auth import create_access_token, decode_access_token, hash_password, verify_password


router = APIRouter(prefix="/auth", tags=["auth"])
bearer = HTTPBearer(auto_error=False)


def auth_user(user: StoredUser) -> AuthUser:
    return AuthUser(
        user_id=user.user_id,
        name=user.name,
        email=user.email,
        role=user.role,
        developer_id=user.developer_id,
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncIOMotorDatabase = Depends(get_database)) -> AuthResponse:
    if await db.users.find_one({"email": payload.email.lower()}, {"_id": 0}):
        raise HTTPException(status_code=409, detail="Email already registered")
    developer_id = None
    if payload.role.value == "DEVELOPER":
        developer = Developer(name=payload.name, email=payload.email, wallet_address=payload.wallet_address)
        await db.developers.insert_one(developer.model_dump(mode="json"))
        developer_id = developer.developer_id
    user = StoredUser(
        name=payload.name,
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        developer_id=developer_id,
    )
    await db.users.insert_one(user.model_dump(mode="json"))
    return AuthResponse(access_token=create_access_token(user.user_id, user.role.value), user=auth_user(user))


@router.post("/login", response_model=AuthResponse)
async def login(payload: LoginRequest, db: AsyncIOMotorDatabase = Depends(get_database)) -> AuthResponse:
    document = await db.users.find_one({"email": payload.email.lower()}, {"_id": 0})
    if not document:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    user = StoredUser(**document)
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return AuthResponse(access_token=create_access_token(user.user_id, user.role.value), user=auth_user(user))


@router.get("/me", response_model=AuthUser)
async def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> AuthUser:
    if not credentials:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        claims = decode_access_token(credentials.credentials)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    document = await db.users.find_one({"user_id": claims.get("user_id")}, {"_id": 0})
    if not document:
        raise HTTPException(status_code=401, detail="User not found")
    return auth_user(StoredUser(**document))
