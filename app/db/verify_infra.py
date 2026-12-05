import asyncio
import logging
from app.db.session_pg import AsyncSessionLocal
from app.db.session_redis import get_redis_client
from app.models.ch_models import init_clickhouse_db
from app.db import init_models
from app.core.config import settings
from celery import Celery

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("verify_infra")

async def verify_postgres():
    logger.info("Checking PostgreSQL connection...")
    try:
        from sqlalchemy import text
        async with AsyncSessionLocal() as session:
            result = await session.execute(text("SELECT 1"))
            val = result.scalar()
            if val == 1:
                logger.info("PostgreSQL connection verified successfully!")
            else:
                raise ValueError("Unexpected result from DB query")
        
        # Initialize PostgreSQL tables
        logger.info("Initializing PostgreSQL models...")
        await init_models()
        return True
    except Exception as e:
        logger.error(f"PostgreSQL verification failed: {e}")
        return False

async def verify_redis():
    logger.info("Checking Redis connection...")
    client = None
    try:
        client = await get_redis_client()
        response = await client.ping()
        if response:
            logger.info("Redis connection verified successfully!")
            return True
        else:
            raise ValueError("Redis ping failed")
    except Exception as e:
        logger.error(f"Redis verification failed: {e}")
        return False
    finally:
        if client:
            await client.aclose()

def verify_clickhouse():
    logger.info("Checking ClickHouse connection...")
    try:
        init_clickhouse_db()
        logger.info("ClickHouse connection and tables verified successfully!")
        return True
    except Exception as e:
        logger.error(f"ClickHouse verification failed: {e}")
        return False

def verify_rabbitmq():
    logger.info("Checking RabbitMQ connection...")
    try:
        celery_app = Celery("verify", broker=settings.CELERY_BROKER_URL)
        # Try connecting to the broker
        with celery_app.connection() as conn:
            conn.ensure_connection(max_retries=2)
        logger.info("RabbitMQ connection verified successfully!")
        return True
    except Exception as e:
        logger.error(f"RabbitMQ verification failed: {e}")
        return False

async def main():
    logger.info("Starting local infrastructure verification...")
    
    # Run postgres verification
    pg_ok = await verify_postgres()
    
    # Run redis verification
    redis_ok = await verify_redis()
    
    # Run ClickHouse verification (synchronous)
    ch_ok = verify_clickhouse()
    
    # Run RabbitMQ verification (synchronous)
    rmq_ok = verify_rabbitmq()
    
    if pg_ok and redis_ok and ch_ok and rmq_ok:
        logger.info("🎉 ALL SYSTEMS ARE ONLINE AND READY FOR DEVELOPMENT!")
    else:
        logger.error("❌ INFRASTRUCTURE VERIFICATION FAILED. Check logs above for details.")
        exit(1)

if __name__ == "__main__":
    asyncio.run(main())
