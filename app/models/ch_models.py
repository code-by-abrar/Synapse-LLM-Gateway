import logging
from app.db.session_ch import get_clickhouse_client

logger = logging.getLogger(__name__)

CREATE_REQUEST_LOGS_TABLE_QUERY = """
CREATE TABLE IF NOT EXISTS request_logs (
    id UUID,
    timestamp DateTime64(3, 'UTC'),
    api_key_hash String,
    user_id Int32,
    model String,
    prompt_tokens UInt32,
    completion_tokens UInt32,
    total_tokens UInt32,
    latency_ms UInt32,
    status_code Int16,
    error_message String
) ENGINE = MergeTree()
ORDER BY (timestamp, user_id, model);
"""

def init_clickhouse_db():
    logger.info("Initializing ClickHouse database schema...")
    client = get_clickhouse_client()
    try:
        # Check client connection
        client.command("SELECT 1")
        # Run table creation query
        client.command(CREATE_REQUEST_LOGS_TABLE_QUERY)
        logger.info("ClickHouse table 'request_logs' initialized successfully.")
    except Exception as e:
        logger.error(f"Failed to initialize ClickHouse DB: {e}")
        raise e
    finally:
        client.close()
