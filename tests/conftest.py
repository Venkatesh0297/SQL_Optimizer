import os

import pytest

# Provide dummy env vars so config objects can be constructed without a real .env
os.environ.setdefault("SNOWFLAKE_ACCOUNT", "test.us-east-1")
os.environ.setdefault("SNOWFLAKE_USER", "test_user")
os.environ.setdefault("SNOWFLAKE_PASSWORD", "test_password")
os.environ.setdefault("S3_BUCKET", "test-bucket")

from sql_optimizer.models import SlowQuery  # noqa: E402


@pytest.fixture
def slow_query() -> SlowQuery:
    return SlowQuery(
        query_id="01b2c3d4-0000",
        query_hash="abc123",
        query_text="SELECT c.name, SUM(o.amount) FROM orders o JOIN customers c "
                   "ON o.customer_id = c.id WHERE o.order_date >= '2026-01-01' "
                   "GROUP BY c.name",
        database_name="ANALYTICS",
        schema_name="PUBLIC",
        warehouse_name="ETL_WH",
        warehouse_size="Large",
        user_name="etl_user",
        total_elapsed_ms=180_000,
        execution_time_ms=175_000,
        compilation_time_ms=900,
        queued_overload_ms=0,
        bytes_scanned=50_000_000_000,
        bytes_spilled_local=2_000_000_000,
        bytes_spilled_remote=0,
        partitions_scanned=9_500,
        partitions_total=10_000,
        rows_produced=1_200,
        executions_last_30d=60,
        start_time="2026-07-21 03:00:00",
    )
