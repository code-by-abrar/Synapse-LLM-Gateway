import os
import logging
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from app.api.routes_auth import router as auth_router
from app.api.routes_gateway import router as gateway_router
from app.api.routes_portal import router as portal_router

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("main")
# httpx logs full request URLs at INFO; keep it quiet so provider URLs don't flood the logs
logging.getLogger("httpx").setLevel(logging.WARNING)

app = FastAPI(
    title="Distributed LLM Gateway",
    description="A production-ready distributed LLM gateway with rate limiting, caching, routing, and analytics.",
    version="1.0.0"
)

# Include Routers
app.include_router(auth_router)
app.include_router(gateway_router)
app.include_router(portal_router)

@app.get("/health", tags=["system"])
def health_check():
    return {"status": "healthy"}

# Ensure frontend build dir exists to prevent startup failures
os.makedirs("frontend/dist", exist_ok=True)
app.mount("/portal", StaticFiles(directory="frontend/dist", html=True), name="portal")
