import pytest
import time
from fastapi import status
from conftest import MOCK_STATE
from app.services.router_service import router_instance

pytestmark = pytest.mark.asyncio

async def create_test_api_key(async_client, email="user@example.com", rate_limit=50):
    """
    Helper to register a user and return an API key with the specified rate limit.
    """
    # 1. Register user
    reg_payload = {
        "email": email,
        "password": "testpassword123"
    }
    reg_response = await async_client.post("/api/auth/register", json=reg_payload)
    assert reg_response.status_code == status.HTTP_201_CREATED

    # 2. Request API Key with the specified rate limit
    key_payload = {
        "email": email,
        "password": "testpassword123",
        "rate_limit": rate_limit
    }
    key_response = await async_client.post("/api/auth/key", json=key_payload)
    assert key_response.status_code == status.HTTP_201_CREATED
    return key_response.json()["api_key"]

async def test_gateway_auth_missing_header(async_client):
    """
    Ensure requests without an Authorization header are blocked.
    """
    payload = {
        "model": "llama3-8b-8192",
        "messages": [{"role": "user", "content": "Hello!"}]
    }
    response = await async_client.post("/v1/chat/completions", json=payload)
    assert response.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)

async def test_gateway_auth_invalid_key(async_client):
    """
    Ensure requests with an invalid API key are rejected with 401.
    """
    payload = {
        "model": "llama3-8b-8192",
        "messages": [{"role": "user", "content": "Hello!"}]
    }
    headers = {"Authorization": "Bearer sk_gtwy_invalidkey12345"}
    response = await async_client.post("/v1/chat/completions", json=payload, headers=headers)
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.json()["detail"] == "Unauthorized: Invalid API Key"

async def test_gateway_routing_primary_success(async_client):
    """
    Verify routing to the primary provider (Groq) under normal conditions.
    """
    api_key = await create_test_api_key(async_client, "primary@example.com")
    headers = {"Authorization": f"Bearer {api_key}"}
    
    payload = {
        "model": "llama3-8b-8192",
        "messages": [{"role": "user", "content": "What is the capital of France?"}]
    }
    
    response = await async_client.post("/v1/chat/completions", json=payload, headers=headers)
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["choices"][0]["message"]["content"] == "Hello from mock Groq!"
    assert data["model"] == "llama3-8b-8192"
    assert data["usage"]["prompt_tokens"] == 15

async def test_gateway_caching(async_client):
    """
    Verify that response caching prevents duplicate calls to the LLM backend.
    """
    api_key = await create_test_api_key(async_client, "caching@example.com")
    headers = {"Authorization": f"Bearer {api_key}"}
    
    payload = {
        "model": "llama3-8b-8192",
        "messages": [{"role": "user", "content": "Test cache prompt"}]
    }

    # First request: Cache MISS, calls mock Groq
    response1 = await async_client.post("/v1/chat/completions", json=payload, headers=headers)
    assert response1.status_code == status.HTTP_200_OK
    assert response1.json()["choices"][0]["message"]["content"] == "Hello from mock Groq!"

    # Change mock server response - should not affect the next call if cache works
    MOCK_STATE["groq_response"] = "Response changed!"

    # Second request: Cache HIT, returns original cached response
    response2 = await async_client.post("/v1/chat/completions", json=payload, headers=headers)
    assert response2.status_code == status.HTTP_200_OK
    assert response2.json()["choices"][0]["message"]["content"] == "Hello from mock Groq!"

    # Third request with different prompt: Cache MISS, returns changed response
    payload2 = {
        "model": "llama3-8b-8192",
        "messages": [{"role": "user", "content": "A different prompt"}]
    }
    response3 = await async_client.post("/v1/chat/completions", json=payload2, headers=headers)
    assert response3.status_code == status.HTTP_200_OK
    assert response3.json()["choices"][0]["message"]["content"] == "Response changed!"

async def test_gateway_rate_limiting(async_client):
    """
    Verify that rate limits are enforced.
    """
    # Create key with a strict limit of 2 requests/minute
    api_key = await create_test_api_key(async_client, "ratelimit@example.com", rate_limit=2)
    headers = {"Authorization": f"Bearer {api_key}"}
    
    # Request 1 (Success)
    p1 = {"model": "llama3-8b-8192", "messages": [{"role": "user", "content": "Rate limit test 1"}]}
    response1 = await async_client.post("/v1/chat/completions", json=p1, headers=headers)
    assert response1.status_code == status.HTTP_200_OK

    # Request 2 (Success)
    p2 = {"model": "llama3-8b-8192", "messages": [{"role": "user", "content": "Rate limit test 2"}]}
    response2 = await async_client.post("/v1/chat/completions", json=p2, headers=headers)
    assert response2.status_code == status.HTTP_200_OK

    # Request 3 (Blocked - 429)
    p3 = {"model": "llama3-8b-8192", "messages": [{"role": "user", "content": "Rate limit test 3"}]}
    response3 = await async_client.post("/v1/chat/completions", json=p3, headers=headers)
    assert response3.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert response3.json()["detail"] == "Too Many Requests. Rate limit exceeded."

async def test_gateway_failover_to_gemini(async_client):
    """
    Verify routing failover to Gemini (Fallback) when Groq (Primary) fails.
    """
    api_key = await create_test_api_key(async_client, "failover@example.com")
    headers = {"Authorization": f"Bearer {api_key}"}
    
    payload = {
        "model": "llama3-8b-8192",
        "messages": [{"role": "user", "content": "Failover request"}]
    }

    # Configure Groq to fail
    MOCK_STATE["groq_fail"] = True

    response = await async_client.post("/v1/chat/completions", json=payload, headers=headers)
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    # Should get response from Gemini
    assert data["choices"][0]["message"]["content"] == "Hello from mock Gemini!"
    # Ensure Gemini token count translations worked
    assert data["usage"]["prompt_tokens"] == 10

async def test_gateway_circuit_breaker(async_client):
    """
    Verify circuit breaker transitions: CLOSED -> OPEN -> HALF_OPEN -> CLOSED.
    """
    api_key = await create_test_api_key(async_client, "circuit@example.com")
    headers = {"Authorization": f"Bearer {api_key}"}
    
    # Initialize state
    assert router_instance.primary_breaker.state == "CLOSED"

    # Configure Groq to fail
    MOCK_STATE["groq_fail"] = True

    # Call 1: Fails Groq, routes to Gemini (use unique prompt to miss cache)
    p1 = {"model": "llama3-8b-8192", "messages": [{"role": "user", "content": "circuit 1"}]}
    res1 = await async_client.post("/v1/chat/completions", json=p1, headers=headers)
    assert res1.status_code == status.HTTP_200_OK
    assert router_instance.primary_breaker.failure_count == 1
    assert router_instance.primary_breaker.state == "CLOSED"

    # Call 2: Fails Groq, routes to Gemini
    p2 = {"model": "llama3-8b-8192", "messages": [{"role": "user", "content": "circuit 2"}]}
    res2 = await async_client.post("/v1/chat/completions", json=p2, headers=headers)
    assert res2.status_code == status.HTTP_200_OK
    assert router_instance.primary_breaker.failure_count == 2
    assert router_instance.primary_breaker.state == "CLOSED"

    # Call 3: Fails Groq, trips circuit to OPEN
    p3 = {"model": "llama3-8b-8192", "messages": [{"role": "user", "content": "circuit 3"}]}
    res3 = await async_client.post("/v1/chat/completions", json=p3, headers=headers)
    assert res3.status_code == status.HTTP_200_OK
    assert router_instance.primary_breaker.state == "OPEN"

    # Turn Groq back to online
    MOCK_STATE["groq_fail"] = False
    MOCK_STATE["groq_response"] = "Groq is back!"

    # Call 4: Since circuit is OPEN, Groq should be bypassed entirely, routing to Gemini.
    p4 = {"model": "llama3-8b-8192", "messages": [{"role": "user", "content": "circuit 4"}]}
    res4 = await async_client.post("/v1/chat/completions", json=p4, headers=headers)
    assert res4.status_code == status.HTTP_200_OK
    assert res4.json()["choices"][0]["message"]["content"] == "Hello from mock Gemini!"
    assert router_instance.primary_breaker.state == "OPEN"

    # Force recovery window to pass (30s) by shifting time back in breaker state
    router_instance.primary_breaker.last_state_change = time.time() - 31.0

    # Call 5: Circuit enters HALF_OPEN, allows a single probe call to Groq, which succeeds
    p5 = {"model": "llama3-8b-8192", "messages": [{"role": "user", "content": "circuit 5"}]}
    res5 = await async_client.post("/v1/chat/completions", json=p5, headers=headers)
    assert res5.status_code == status.HTTP_200_OK
    assert res5.json()["choices"][0]["message"]["content"] == "Groq is back!"
    assert router_instance.primary_breaker.state == "CLOSED"
    assert router_instance.primary_breaker.failure_count == 0

async def test_gateway_rejects_stream_requests(async_client):
    """
    stream=true must get a clear 400 rather than silently failing over to Gemini.
    """
    api_key = await create_test_api_key(async_client, "stream@example.com")
    headers = {"Authorization": f"Bearer {api_key}"}

    payload = {
        "model": "llama3-8b-8192",
        "messages": [{"role": "user", "content": "Stream please"}],
        "stream": True
    }
    response = await async_client.post("/v1/chat/completions", json=payload, headers=headers)
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "Streaming is not supported" in response.json()["detail"]

async def test_cache_key_includes_generation_params():
    """
    Any parameter that changes the output must change the cache key.
    """
    from app.schemas.llm_schemas import ChatCompletionRequest
    from app.services.cache_service import generate_cache_key

    base = {"model": "llama3-8b-8192", "messages": [{"role": "user", "content": "hi"}]}
    base_key = generate_cache_key(1, ChatCompletionRequest(**base))

    variants = [
        {"stop": ["\n"]},
        {"n": 2},
        {"presence_penalty": 0.5},
        {"frequency_penalty": 0.5},
        {"temperature": 0.2},
        {"model": "other-model"},
    ]
    for extra in variants:
        key = generate_cache_key(1, ChatCompletionRequest(**{**base, **extra}))
        assert key != base_key, f"cache key ignores {list(extra)[0]}"

async def test_gateway_rejects_tool_requests(async_client):
    """
    tools must get a clear 400 instead of being silently dropped.
    """
    api_key = await create_test_api_key(async_client, "tools@example.com")
    headers = {"Authorization": f"Bearer {api_key}"}

    payload = {
        "model": "llama3-8b-8192",
        "messages": [{"role": "user", "content": "What's the weather?"}],
        "tools": [{"type": "function", "function": {"name": "get_weather", "parameters": {}}}]
    }
    response = await async_client.post("/v1/chat/completions", json=payload, headers=headers)
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "Tool calling is not supported" in response.json()["detail"]
