import json
import logging
import uuid
from datetime import datetime, timezone
import redis
from app.workers.celery_app import celery_app
from app.db.session_redis import settings as redis_settings
from app.db.session_ch import get_clickhouse_client

logger = logging.getLogger(__name__)

REDIS_LOGS_KEY = "gateway_logs_buffer"

def get_sync_redis_client():
    """
    Standard synchronous Redis connection for the Celery worker process.
    (Celery synchronous execution context matches better with a synchronous client).
    """
    return redis.from_url(redis_settings.REDIS_URL, decode_responses=True)

@celery_app.task(name="app.workers.tasks.log_request_task")
def log_request_task(log_data: dict):
    """
    Fire-and-forget task triggered from FastAPI.
    Appends the request details to the Redis list buffer.
    """
    try:
        r = get_sync_redis_client()
        r.rpush(REDIS_LOGS_KEY, json.dumps(log_data))
        logger.debug("Request log appended to Redis buffer.")
    except Exception as e:
        logger.error(f"Failed to buffer request log in Redis: {e}")

@celery_app.task(name="app.workers.tasks.flush_logs_to_clickhouse")
def flush_logs_to_clickhouse():
    """
    Periodic task triggered by Celery Beat every 5 seconds.
    Atomically drains the Redis log buffer and performs a batch insert into ClickHouse.
    """
    r = get_sync_redis_client()
    
    # Check if there are any buffered logs
    if not r.exists(REDIS_LOGS_KEY):
        return "No logs to flush."

    # Atomically rename key to isolate new incoming logs from current batch
    temp_key = f"{REDIS_LOGS_KEY}_temp_{uuid.uuid4()}"
    try:
        r.rename(REDIS_LOGS_KEY, temp_key)
    except redis.exceptions.ResponseError:
        # Key was probably deleted/flushed in another thread, ignore
        return "Logs key rename bypassed."

    # Fetch all elements from temp key
    raw_logs = r.lrange(temp_key, 0, -1)
    
    if not raw_logs:
        r.delete(temp_key)
        return "Log buffer was empty."

    logger.info(f"Drained {len(raw_logs)} logs from Redis. Preparing batch write to ClickHouse...")

    # Parse and format rows for ClickHouse insert
    column_names = [
        'id', 'timestamp', 'api_key_hash', 'user_id', 'model',
        'prompt_tokens', 'completion_tokens', 'total_tokens',
        'latency_ms', 'status_code', 'error_message'
    ]
    
    rows = []
    for raw in raw_logs:
        try:
            log = json.loads(raw)
            # Parse ISO timestamp string back to Python datetime
            ts = datetime.fromisoformat(log['timestamp'])
            
            rows.append([
                uuid.UUID(log['id']),
                ts,
                log['api_key_hash'],
                int(log['user_id']),
                log['model'],
                int(log['prompt_tokens']),
                int(log['completion_tokens']),
                int(log['total_tokens']),
                int(log['latency_ms']),
                int(log['status_code']),
                log.get('error_message') or ""
            ])
        except Exception as parse_err:
            logger.error(f"Error parsing log payload: {parse_err}. Raw data: {raw}")

    # Batch insert to ClickHouse
    if rows:
        try:
            ch_client = get_clickhouse_client()
            ch_client.insert('request_logs', rows, column_names=column_names)
            ch_client.close()
            logger.info(f"Successfully batch-inserted {len(rows)} logs to ClickHouse.")
            # Successfully written, delete temp buffer in Redis
            r.delete(temp_key)
            return f"Flushed {len(rows)} logs."
        except Exception as ch_err:
            logger.error(f"ClickHouse batch insert failed: {ch_err}. Re-queueing logs...")
            # Restore logs back to main Redis buffer so we don't lose them
            for raw in raw_logs:
                r.lpush(REDIS_LOGS_KEY, raw)
            r.delete(temp_key)
            raise ch_err
    else:
        r.delete(temp_key)
        return "No valid rows parsed."
