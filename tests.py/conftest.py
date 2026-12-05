import asyncio
import threading
import time
import socket
import pytest
import uvicorn
from fastapi import FastAPI, Response, Request
from sqlalchemy import text
from app.core.config import settings
from sqlalchemy.pool import NullPool
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
import app.db.session_pg

# Re-bind PostgreSQL engine with NullPool for tests to prevent connection sharing issues
test_engine = create_async_engine(
    settings.async_database_url,
    echo=False,
    poolclass=NullPool
)
app.db.session_pg.engine = test_engine
app.db.session_pg.AsyncSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False
)
from app.db.session_pg import AsyncSessionLocal
from app.main import app as fastapi_app
from app.db.session_redis import get_redis_client
from app.db.session_ch import get_clickhouse_client
from app.models.ch_models import init_clickhouse_db
from app.db import init_models
import httpx

# Global dict to control mock LLM server behavior dynamically per test
MOCK_STATE = {
    "groq_fail": False,
    "groq_fail_status": 500,
    "gemini_fail": False,
    "gemini_fail_status": 500,
    "groq_latency": 0.0,
    "gemini_latency": 0.0,
    "groq_response": "Hello from mock Groq!",
    "gemini_response": "Hello from mock Gemini!"
}

def find_free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("", 0))
        return s.getsockname()[1]

# Create a tiny mock LLM provider application
mock_app = FastAPI()

@mock_app.post("/openai/v1/chat/completions")
async def mock_groq_completions(request: Request, response: Response):
    if MOCK_STATE["groq_latency"] > 0:
        await asyncio.sleep(MOCK_STATE["groq_latency"])
    
    if MOCK_STATE["groq_fail"]:
        response.status_code = MOCK_STATE["groq_fail_status"]
        return {"error": "Simulated Groq Failure"}

    payload = await request.json()
    model = payload.get("model", "llama3-8b-8192")

    return {
        "id": "chatcmpl-mock-groq",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": MOCK_STATE["groq_response"]
                },
                "finish_reason": "stop"
            }
        ],
        "usage": {
            "prompt_tokens": 15,
            "completion_tokens": 25,
            "total_tokens": 40
        }
    }

@mock_app.post("/v1beta/models/{model_path}:generateContent")
async def mock_gemini_generate(model_path: str, request: Request, response: Response):
    if MOCK_STATE["gemini_latency"] > 0:
        await asyncio.sleep(MOCK_STATE["gemini_latency"])

    if MOCK_STATE["gemini_fail"]:
        response.status_code = MOCK_STATE["gemini_fail_status"]
        return {"error": "Simulated Gemini Failure"}

    return {
        "candidates": [
            {
                "content": {
                    "role": "model",
                    "parts": [
                        {
                            "text": MOCK_STATE["gemini_response"]
                        }
                    ]
                },
                "finishReason": "STOP"
            }
        ],
        "usageMetadata": {
            "promptTokenCount": 10,
            "candidatesTokenCount": 20,
            "totalTokenCount": 30
        }
    }

class UvicornThreadServer(uvicorn.Server):
    def install_signal_handlers(self):
        pass

@pytest.fixture(scope="session", autouse=True)
def mock_llm_server():
    """
    Spawns the local Mock LLM Server in a background thread
    and overrides base URLs in application settings.
    """
    port = find_free_port()
    config = uvicorn.Config(mock_app, host="127.0.0.1", port=port, log_level="warning")
    server = UvicornThreadServer(config)
    
    thread = threading.Thread(target=server.run)
    thread.daemon = True
    thread.start()

    # Wait for server to start up
    time.sleep(1.0)

    # Backup original URLs
    old_groq_url = settings.GROQ_BASE_URL
    old_gemini_url = settings.GEMINI_BASE_URL

    # Override Settings
    settings.GROQ_BASE_URL = f"http://127.0.0.1:{port}"
    settings.GEMINI_BASE_URL = f"http://127.0.0.1:{port}"

    yield server

    # Restore Settings
    settings.GROQ_BASE_URL = old_groq_url
    settings.GEMINI_BASE_URL = old_gemini_url
    server.should_exit = True
    thread.join(timeout=2.0)

_db_initialized = False

@pytest.fixture(autouse=True)
async def setup_db_tables():
    """
    Ensures all PostgreSQL and ClickHouse database structures are ready.
    """
    global _db_initialized
    if not _db_initialized:
        await init_models()
        init_clickhouse_db()
        _db_initialized = True

@pytest.fixture(autouse=True)
async def clean_db():
    """
    Cleans up databases (PostgreSQL, Redis, ClickHouse) before/after each test.
    """
    # 1. Disconnect Redis pool to clear cached connections bound to previous closed event loops
    from app.db.session_redis import redis_pool
    try:
        await redis_pool.disconnect()
    except Exception:
        pass
    redis_pool._created_connections = []
    redis_pool._available_connections = []
    redis_pool._in_use_connections = set()

    # 2. Reset Mock state settings
    MOCK_STATE["groq_fail"] = False
    MOCK_STATE["groq_fail_status"] = 500
    MOCK_STATE["gemini_fail"] = False
    MOCK_STATE["gemini_fail_status"] = 500
    MOCK_STATE["groq_latency"] = 0.0
    MOCK_STATE["gemini_latency"] = 0.0
    MOCK_STATE["groq_response"] = "Hello from mock Groq!"
    MOCK_STATE["gemini_response"] = "Hello from mock Gemini!"

    # 3. Reset Circuit Breaker State in memory
    from app.services.router_service import router_instance
    router_instance.primary_breaker.state = "CLOSED"
    router_instance.primary_breaker.failure_count = 0
    router_instance.primary_breaker.last_state_change = 0.0

    # 4. Clean databases
    # PostgreSQL
    async with AsyncSessionLocal() as session:
        await session.execute(text("TRUNCATE TABLE api_keys CASCADE;"))
        await session.execute(text("TRUNCATE TABLE users CASCADE;"))
        await session.commit()

    # Redis
    r = await get_redis_client()
    await r.flushdb()
    await r.aclose()

    # ClickHouse
    ch = get_clickhouse_client()
    ch.command("TRUNCATE TABLE request_logs")
    ch.close()

@pytest.fixture
async def async_client():
    async with httpx.AsyncClient(app=fastapi_app, base_url="http://test") as client:
        yield client
