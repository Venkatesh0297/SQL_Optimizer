"""Stage 1 — pull slow queries from QUERY_HISTORY and land them in S3."""

from __future__ import annotations

import logging

from .config import PipelineConfig
from .models import SlowQuery
from .s3_store import S3Store
from .snowflake_client import SnowflakeClient

logger = logging.getLogger(__name__)

# Deduplicates by query_hash so we analyze each recurring pattern once, and
# joins back to 30-day execution counts so savings can be annualized.
SLOW_QUERY_SQL = """
WITH recent AS (
    SELECT
        query_id,
        query_parameterized_hash                          AS query_hash,
        query_text,
        database_name,
        schema_name,
        warehouse_name,
        warehouse_size,
        user_name,
        total_elapsed_time                                AS total_elapsed_ms,
        execution_time                                    AS execution_time_ms,
        compilation_time                                  AS compilation_time_ms,
        queued_overload_time                              AS queued_overload_ms,
        bytes_scanned,
        bytes_spilled_to_local_storage                    AS bytes_spilled_local,
        bytes_spilled_to_remote_storage                   AS bytes_spilled_remote,
        partitions_scanned,
        partitions_total,
        rows_produced,
        start_time,
        ROW_NUMBER() OVER (
            PARTITION BY query_parameterized_hash
            ORDER BY total_elapsed_time DESC
        ) AS rn
    FROM snowflake.account_usage.query_history
    WHERE start_time >= DATEADD('hour', -%(lookback_hours)s, CURRENT_TIMESTAMP())
      AND execution_status = 'SUCCESS'
      AND query_type IN ('SELECT', 'INSERT', 'UPDATE', 'DELETE', 'MERGE',
                         'CREATE_TABLE_AS_SELECT')
      AND total_elapsed_time >= %(threshold_ms)s
      AND warehouse_name IS NOT NULL
      AND query_tag != 'sql_optimizer'          -- never analyze our own queries
),
frequency AS (
    SELECT query_parameterized_hash AS query_hash, COUNT(*) AS executions_last_30d
    FROM snowflake.account_usage.query_history
    WHERE start_time >= DATEADD('day', -30, CURRENT_TIMESTAMP())
    GROUP BY 1
)
SELECT r.*, COALESCE(f.executions_last_30d, 1) AS executions_last_30d
FROM recent r
LEFT JOIN frequency f USING (query_hash)
WHERE r.rn = 1
ORDER BY r.total_elapsed_ms * COALESCE(f.executions_last_30d, 1) DESC
LIMIT %(max_queries)s
"""


class QueryExtractor:
    def __init__(
        self,
        snowflake: SnowflakeClient | None = None,
        s3: S3Store | None = None,
        config: PipelineConfig | None = None,
    ):
        self.snowflake = snowflake or SnowflakeClient()
        self.s3 = s3 or S3Store()
        self.config = config or PipelineConfig()

    def fetch_slow_queries(self) -> list[SlowQuery]:
        rows = self.snowflake.fetch_all(
            SLOW_QUERY_SQL,
            {
                "lookback_hours": self.config.lookback_hours,
                "threshold_ms": self.config.slow_query_threshold_ms,
                "max_queries": self.config.max_queries_per_run,
            },
        )
        queries = []
        for row in rows:
            row.pop("rn", None)
            row = {k: (v if v is not None else 0) if k.endswith(("_ms", "scanned", "total", "produced", "local", "remote")) else v
                   for k, v in row.items()}
            queries.append(SlowQuery.from_dict({**row, "start_time": str(row["start_time"])}))
        logger.info("Found %d slow query patterns", len(queries))
        return queries

    def run(self, run_date: str, run_id: str) -> tuple[str, int]:
        """Extract and land in S3. Returns (s3_key, count)."""
        queries = self.fetch_slow_queries()
        key = self.s3.write_records(
            "slow_queries", run_date, run_id, [q.to_dict() for q in queries]
        )
        return key, len(queries)
