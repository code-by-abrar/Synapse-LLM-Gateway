import redis.asyncio as redis
from app.core.config import settings

# Connection pool setup to avoid creating a new connection per request
redis_pool = redis.ConnectionPool.from_url(
    settings.REDIS_URL,
    decode_responses=True, # Returns strings instead of bytes
    max_connections=100
)

async def get_redis_client() -> redis.Redis:
    return redis.Redis(connection_pool=redis_pool)