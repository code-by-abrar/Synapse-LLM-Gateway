from fastapi import APIRouter, Depends, HTTPException, status, Header
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.db.session_pg import get_db
from app.models.pg_models import User, APIKey
from app.services.auth_service import verify_password, create_api_key_for_user
from app.db.session_ch import get_clickhouse_client
from app.core.config import settings
from pydantic import BaseModel, EmailStr
from typing import List, Optional
import jwt
from datetime import datetime, timedelta, timezone
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/portal", tags=["portal"])

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str

class KeyCreateRequest(BaseModel):
    rate_limit: int = 50

# JWT Auth Utilities
def create_token(user_id: int) -> str:
    payload = {
        "sub": str(user_id),
        "exp": datetime.now(timezone.utc) + timedelta(days=7)
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")

async def get_current_user_id(authorization: Optional[str] = Header(None)) -> int:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid authentication token"
        )
    token = authorization.split(" ")[1]
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
        return int(payload["sub"])
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token"
        )

# Authentication Endpoints
@router.post("/login")
async def portal_login(req: LoginRequest, db: AsyncSession = Depends(get_db)):
    query = select(User).where(User.email == req.email)
    result = await db.execute(query)
    user = result.scalars().first()
    
    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    
    token = create_token(user.id)
    return {"token": token, "email": user.email}

@router.post("/register")
async def portal_register(req: RegisterRequest, db: AsyncSession = Depends(get_db)):
    # Check duplicate
    query = select(User).where(User.email == req.email)
    result = await db.execute(query)
    if result.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A user with this email already exists."
        )
    
    from app.services.auth_service import hash_password
    hashed_pwd = hash_password(req.password)
    new_user = User(email=req.email, hashed_password=hashed_pwd, is_active=True)
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    
    token = create_token(new_user.id)
    return {"token": token, "email": new_user.email}

# API Keys Endpoints
@router.get("/keys")
async def get_keys(user_id: int = Depends(get_current_user_id), db: AsyncSession = Depends(get_db)):
    query = select(APIKey).where(APIKey.user_id == user_id).order_by(APIKey.created_at.desc())
    result = await db.execute(query)
    keys = result.scalars().all()
    return [{
        "id": k.id,
        "hashed_key": k.hashed_key[:12] + "...",
        "rate_limit": k.rate_limit,
        "is_active": k.is_active,
        "created_at": k.created_at.isoformat() if k.created_at else None
    } for k in keys]

@router.post("/keys")
async def generate_key(req: KeyCreateRequest, user_id: int = Depends(get_current_user_id), db: AsyncSession = Depends(get_db)):
    # Enforce a strict default rate limit for now. Can be updated later based on subscription tier.
    fixed_rate_limit = 50
    raw_key = await create_api_key_for_user(db, user_id, fixed_rate_limit)
    return {"api_key": raw_key}

@router.post("/keys/{key_id}/toggle")
async def toggle_key(key_id: int, user_id: int = Depends(get_current_user_id), db: AsyncSession = Depends(get_db)):
    query = select(APIKey).where(APIKey.id == key_id, APIKey.user_id == user_id)
    result = await db.execute(query)
    api_key = result.scalars().first()
    
    if not api_key:
        raise HTTPException(status_code=404, detail="API Key not found")
        
    api_key.is_active = not api_key.is_active
    await db.commit()
    return {"is_active": api_key.is_active}

@router.delete("/keys/{key_id}")
async def delete_key(key_id: int, user_id: int = Depends(get_current_user_id), db: AsyncSession = Depends(get_db)):
    query = select(APIKey).where(APIKey.id == key_id, APIKey.user_id == user_id)
    result = await db.execute(query)
    api_key = result.scalars().first()
    
    if not api_key:
        raise HTTPException(status_code=404, detail="API Key not found")
        
    await db.delete(api_key)
    await db.commit()
    return {"status": "deleted"}

# ClickHouse Analytics & Logs Endpoints
@router.get("/analytics")
async def get_analytics(user_id: int = Depends(get_current_user_id)):
    """
    Fetches aggregated dashboard metrics from ClickHouse logs for this user.
    If ClickHouse has no data yet, returns realistic mock data for UI demo.
    """
    try:
        ch_client = get_clickhouse_client()
        
        # 1. Total Requests
        total_req = ch_client.command(
            "SELECT count() FROM request_logs WHERE user_id = %(uid)s",
            {"uid": user_id}
        )
        
        # If no requests exist yet, return actual zeroes instead of mock data
        if total_req == 0:
            ch_client.close()
            return {
                "total_requests": 0,
                "avg_latency": 0,
                "cache_hit_rate": 0,
                "hourly_labels": [],
                "hourly_counts": [],
                "hourly_latencies": []
            }

        # 2. Avg Latency
        avg_latency = ch_client.command(
            "SELECT round(avg(latency_ms)) FROM request_logs WHERE user_id = %(uid)s",
            {"uid": user_id}
        )
        
        # 3. Cache hit rate
        cache_hits = ch_client.command(
            "SELECT count() FROM request_logs WHERE user_id = %(uid)s AND error_message = 'CACHED'",
            {"uid": user_id}
        )
        cache_hit_rate = round((cache_hits / total_req) * 100) if total_req > 0 else 0
        
        # 4. Logs over last 24 hours grouped by hour
        hourly_query = """
            SELECT toStartOfHour(timestamp) as hour, count() as count, round(avg(latency_ms)) as avg_lat
            FROM request_logs 
            WHERE user_id = %(uid)s AND timestamp >= subtractHours(now(), 24)
            GROUP BY hour 
            ORDER BY hour ASC
        """
        hourly_res = ch_client.query(hourly_query, {"uid": user_id})
        
        labels = []
        counts = []
        latencies = []
        for row in hourly_res.result_rows:
            # Format hour string
            labels.append(row[0].strftime("%H:00"))
            counts.append(row[1])
            latencies.append(row[2])
            
        ch_client.close()
        
        return {
            "total_requests": total_req,
            "avg_latency": avg_latency or 0,
            "cache_hit_rate": cache_hit_rate,
            "hourly_labels": labels,
            "hourly_counts": counts,
            "hourly_latencies": latencies
        }
    except Exception as e:
        logger.error(f"ClickHouse query failed, returning zeroes: {e}")
        return {
            "total_requests": 0,
            "avg_latency": 0,
            "cache_hit_rate": 0,
            "hourly_labels": [],
            "hourly_counts": [],
            "hourly_latencies": []
        }

@router.get("/logs")
async def get_logs(user_id: int = Depends(get_current_user_id)):
    """
    Fetches the 50 most recent request logs from ClickHouse.
    """
    try:
        ch_client = get_clickhouse_client()
        query = """
            SELECT id, timestamp, model, prompt_tokens, completion_tokens, total_tokens, latency_ms, status_code, error_message
            FROM request_logs 
            WHERE user_id = %(uid)s 
            ORDER BY timestamp DESC 
            LIMIT 50
        """
        res = ch_client.query(query, {"uid": user_id})
        ch_client.close()
        
        logs = []
        for row in res.result_rows:
            logs.append({
                "id": str(row[0]),
                "timestamp": row[1].isoformat(),
                "model": row[2],
                "prompt_tokens": row[3],
                "completion_tokens": row[4],
                "total_tokens": row[5],
                "latency_ms": row[6],
                "status_code": row[7],
                "error_message": row[8]
            })
            
        if not logs:
            return []
            
        return logs
    except Exception as e:
        logger.error(f"ClickHouse logs fetch failed, returning empty list: {e}")
        return []
