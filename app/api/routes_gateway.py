from fastapi import APIRouter, Depends, HTTPException, Response, status
from app.schemas.llm_schemas import ChatCompletionRequest, ChatCompletionResponse
from app.api.dependencies import get_current_api_key
from app.models.pg_models import APIKey
from datetime import datetime, timezone
import time
import uuid

router = APIRouter(prefix="/v1", tags=["gateway"])

@router.post("/chat/completions", response_model=ChatCompletionResponse)
async def chat_completions(
    payload: ChatCompletionRequest,
    response: Response,
    api_key: APIKey = Depends(get_current_api_key)
):
    # The gateway buffers the full upstream response, so it cannot stream yet.
    # Reject explicitly instead of forwarding stream=true upstream, where the SSE
    # body would fail JSON parsing and trigger a spurious failover.
    if payload.stream:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Streaming is not supported yet. Send the request with stream=false."
        )

    # Tool calling is not supported yet: fail loudly rather than drop the tools.
    if any(f is not None for f in (payload.tools, payload.tool_choice, payload.functions, payload.function_call)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tool calling is not supported yet. Remove tools, tool_choice, functions and function_call from the request."
        )

    t0 = time.perf_counter()
    user_id = api_key.user_id
    
    # 1. Check cache first
    from app.services.cache_service import get_cached_response, set_cached_response
    cached_res = await get_cached_response(user_id, payload)
    if cached_res:
        # Trigger Celery logging task directly
        log_data = {
            "id": str(uuid.uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "api_key_hash": api_key.hashed_key,
            "user_id": api_key.user_id,
            "model": cached_res.get("model", payload.model),
            "prompt_tokens": cached_res.get("usage", {}).get("prompt_tokens", 0),
            "completion_tokens": cached_res.get("usage", {}).get("completion_tokens", 0),
            "total_tokens": cached_res.get("usage", {}).get("total_tokens", 0),
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "status_code": 200,
            "error_message": "CACHED"
        }
        from app.workers.tasks import log_request_task
        log_request_task.delay(log_data)
        response.headers["X-Cache"] = "HIT"
        response.headers["X-Gateway-Provider"] = "cache"
        response.headers["X-Gateway-Latency-Ms"] = str(log_data["latency_ms"])
        return cached_res

    # 2. Route request dynamically using Circuit Breaker and Fallback
    from app.services.router_service import router_instance
    from app.workers.tasks import log_request_task
    
    response_data = None
    status_code = 200
    error_msg = ""

    try:
        provider, response_data = await router_instance.route_request(payload)
        # Store in cache
        await set_cached_response(user_id, payload, response_data)
        response.headers["X-Cache"] = "MISS"
        response.headers["X-Gateway-Provider"] = provider
        response.headers["X-Gateway-Latency-Ms"] = str(int((time.perf_counter() - t0) * 1000))
        return response_data
    except Exception as e:
        status_code = 500
        error_msg = str(e)
        raise e
    finally:
        # Trigger Celery logging task directly inside finally block (ensures it runs on exceptions)
        prompt_tokens = 0
        completion_tokens = 0
        total_tokens = 0
        model = payload.model
        
        if response_data:
            model = response_data.get("model", payload.model)
            usage = response_data.get("usage", {})
            prompt_tokens = usage.get("prompt_tokens", 0)
            completion_tokens = usage.get("completion_tokens", 0)
            total_tokens = usage.get("total_tokens", 0)

        log_data = {
            "id": str(uuid.uuid4()),
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "api_key_hash": api_key.hashed_key,
            "user_id": api_key.user_id,
            "model": model,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "status_code": status_code,
            "error_message": error_msg
        }
        log_request_task.delay(log_data)
