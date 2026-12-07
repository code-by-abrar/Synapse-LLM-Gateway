import hashlib
import json
import logging
from typing import Optional
from app.db.session_redis import get_redis_client
from app.schemas.llm_schemas import ChatCompletionRequest

logger = logging.getLogger(__name__)

def generate_cache_key(user_id: int, payload: ChatCompletionRequest) -> str:
    """
    Generates a deterministic SHA-256 hash based on user ID and request payload features
    to partition cache keys securely per user.
    """
    # Extract cache-relevant features
    payload_dict = {
        "model": payload.model,
        "messages": [{"role": m.role, "content": m.content} for m in payload.messages],
        "temperature": payload.temperature,
        "max_tokens": payload.max_tokens,
        "top_p": payload.top_p,
        "n": payload.n,
        "stop": payload.stop,
        "presence_penalty": payload.presence_penalty,
        "frequency_penalty": payload.frequency_penalty,
    }
    # Canonical serialization
    serialized_payload = json.dumps(payload_dict, sort_keys=True)
    payload_hash = hashlib.sha256(serialized_payload.encode("utf-8")).hexdigest()
    return f"cache:user:{user_id}:{payload_hash}"

async def get_cached_response(user_id: int, payload: ChatCompletionRequest) -> Optional[dict]:
    """
    Attempts to retrieve a cached completion response for the user.
    """
    cache_key = generate_cache_key(user_id, payload)
    redis_client = await get_redis_client()
    try:
        cached_data = await redis_client.get(cache_key)
        if cached_data:
            logger.info(f"Cache HIT for user_id={user_id} using key={cache_key}")
            return json.loads(cached_data)
        logger.info(f"Cache MISS for user_id={user_id} using key={cache_key}")
        return None
    except Exception as e:
        logger.error(f"Error checking cache in Redis: {e}")
        return None
    finally:
        await redis_client.aclose()

async def set_cached_response(user_id: int, payload: ChatCompletionRequest, response: dict, ttl_seconds: int = 3600) -> None:
    """
    Saves the completion response inside Redis under a deterministic cache key.
    """
    cache_key = generate_cache_key(user_id, payload)
    redis_client = await get_redis_client()
    try:
        await redis_client.set(cache_key, json.dumps(response), ex=ttl_seconds)
        logger.info(f"Stored response in Redis cache for user_id={user_id} (TTL={ttl_seconds}s)")
    except Exception as e:
        logger.error(f"Error saving cache response to Redis: {e}")
    finally:
        await redis_client.aclose()