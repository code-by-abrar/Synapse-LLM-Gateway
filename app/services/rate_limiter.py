import time
import logging
import secrets
from app.db.session_redis import get_redis_client

logger = logging.getLogger(__name__)

# Sliding Window Rate Limiting Lua Script
# KEYS[1]: Sorted Set key for this API key (e.g. rate_limit:api_key_hash)
# ARGV[1]: Current timestamp in milliseconds
# ARGV[2]: Window size in milliseconds (e.g., 60000 for 1 minute)
# ARGV[3]: Maximum request limit
# ARGV[4]: Unique ID for the current request
LUA_RATE_LIMITER_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local request_id = ARGV[4]
local clear_before = now - window

-- Remove requests older than the sliding window boundary
redis.call('ZREMRANGEBYSCORE', key, 0, clear_before)

-- Count remaining requests in this window
local current_requests = redis.call('ZCARD', key)

if current_requests < limit then
    -- Log the request timestamp and unique ID
    redis.call('ZADD', key, now, request_id)
    -- Set TTL to ensure key cleanup when idle
    redis.call('EXPIRE', key, math.ceil(window / 1000) + 10)
    return 1 -- Allowed
else
    return 0 -- Blocked
end
"""

async def is_rate_limited(api_key_hash: str, limit: int, window_ms: int = 60000) -> bool:
    """
    Queries Redis to evaluate if the API key exceeds its rate limit in the current sliding window.
    Returns:
        True if rate limited (request should be blocked)
        False if under limit (request should be allowed)
    """
    key = f"rate_limit:{api_key_hash}"
    now_ms = int(time.time() * 1000)
    request_id = f"{now_ms}_{secrets.token_hex(4)}"

    redis_client = await get_redis_client()
    try:
        result = await redis_client.eval(
            LUA_RATE_LIMITER_SCRIPT,
            1,
            key,
            str(now_ms),
            str(window_ms),
            str(limit),
            request_id
        )
        return result == 0
    except Exception as e:
        logger.error(f"Redis rate limiting failed: {e}. Defaulting to fail-open (allowing request).")
        return False
    finally:
        await redis_client.aclose()
