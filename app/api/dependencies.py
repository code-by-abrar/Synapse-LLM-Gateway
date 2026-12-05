from fastapi import Security, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.db.session_pg import get_db
from app.core.security import hash_api_key
from app.models.pg_models import APIKey
from app.services.rate_limiter import is_rate_limited

# Declare the standard HTTP Bearer security scheme
security = HTTPBearer(auto_error=True)

async def get_current_api_key(
    credentials: HTTPAuthorizationCredentials = Security(security),
    db: AsyncSession = Security(get_db)
) -> APIKey:
    """
    Dependency that validates the Bearer API Key header against PostgreSQL
    and executes sliding-window rate limit validation in Redis.
    """
    raw_key = credentials.credentials
    hashed_key = hash_api_key(raw_key)

    # 1. Verify API Key exists and is active in PostgreSQL
    query = select(APIKey).where(APIKey.hashed_key == hashed_key, APIKey.is_active == True)
    result = await db.execute(query)
    api_key_record = result.scalars().first()

    if not api_key_record:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized: Invalid API Key"
        )

    # 2. Check Sliding Window Rate Limit in Redis
    if await is_rate_limited(hashed_key, api_key_record.rate_limit):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too Many Requests. Rate limit exceeded."
        )

    return api_key_record
