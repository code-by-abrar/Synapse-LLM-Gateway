from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session_pg import get_db
from app.schemas.user_schemas import UserCreate, UserRegisterResponse
from app.services.auth_service import create_user_with_key, verify_password, create_api_key_for_user
from app.models.pg_models import User
from sqlalchemy.future import select
from pydantic import BaseModel

router = APIRouter(prefix="/api/auth", tags=["auth"])

class KeyRequest(BaseModel):
    email: str
    password: str
    rate_limit: int = 50

@router.post("/register", response_model=UserRegisterResponse, status_code=status.HTTP_201_CREATED)
async def register_user(user_in: UserCreate, db: AsyncSession = Depends(get_db)):
    try:
        db_user, raw_key = await create_user_with_key(db, user_in)
        return {
            "user": db_user,
            "api_key": raw_key
        }
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )

@router.post("/key", status_code=status.HTTP_201_CREATED)
async def generate_new_key(req: KeyRequest, db: AsyncSession = Depends(get_db)):
    # Authenticate user first
    query = select(User).where(User.email == req.email)
    result = await db.execute(query)
    user = result.scalars().first()
    
    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    
    raw_key = await create_api_key_for_user(db, user.id, req.rate_limit)
    return {
        "api_key": raw_key,
        "rate_limit": req.rate_limit
    }
