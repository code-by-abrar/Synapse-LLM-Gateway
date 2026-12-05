import asyncio
import logging
from app.db.session_pg import engine
from app.models.pg_models import Base

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def init_models():
    logger.info("Creating PostgreSQL tables asynchronously...")
    async with engine.begin() as conn:
        # Development ke liye: Drop all (optional) and create all
        # await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Tables created successfully!")

if __name__ == "__main__":
    asyncio.run(init_models())