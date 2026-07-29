"""Stage 4 — persist results to Snowflake and compute credits saved.

Credits saved per execution = (time saved in hours) * (credits/hour for the
warehouse the query normally runs on). Monthly savings extrapolate using the
query pattern's execution count over the trailing 30 days.
"""

from __future__ import annotations

import logging
from typing import Any

from .config import CREDITS_PER_HOUR
from .models import Recommendation, SlowQuery, TestResult
from .s3_store import S3Store
from .snowflake_client import SnowflakeClient

logger = logging.getLogger(__name__)

INSERT_SQL = """
INSERT INTO optimization_results (
    run_id, run_date, query_id, query_hash, warehouse_name, warehouse_size,
    issue_category, diagnosis, rewritten_query, ddl_suggestions, confidence,
    expected_improvement_pct, tested, results_match, passed,
    original_ms, rewritten_ms, measured_improvement_pct,
    executions_last_30d, credits_saved_per_run, credits_saved_monthly
) VALUES (
    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
)
"""


def credits_saved_per_run(warehouse_size: str, time_saved_ms: float) -> float:
    rate = CREDITS_PER_HOUR.get(warehouse_size, 1.0)
    return max(0.0, round(time_saved_ms / 3_600_000 * rate, 6))


class SavingsTracker:
    def __init__(self, snowflake: SnowflakeClient | None = None, s3: S3Store | None = None):
        self.snowflake = snowflake or SnowflakeClient()
        self.s3 = s3 or S3Store()

    def build_rows(self, run_date: str, run_id: str) -> list[tuple]:
        queries = {
            r["query_id"]: SlowQuery.from_dict(r)
            for r in self.s3.read_records("slow_queries", run_date, run_id)
        }
        recs = {
            r["query_id"]: Recommendation.from_dict(r)
            for r in self.s3.read_records("recommendations", run_date, run_id)
        }
        tests: dict[str, dict[str, Any]] = {
            r["query_id"]: r for r in self.s3.read_records("test_results", run_date, run_id)
        }

        rows = []
        for query_id, rec in recs.items():
            query = queries.get(query_id)
            if query is None:
                continue
            test = tests.get(query_id, {})
            passed = bool(test.get("passed", False))

            if passed:
                # Measured savings, scaled from the XS test warehouse ratio to
                # the production run time on the production warehouse.
                improvement = float(test.get("improvement_pct", 0.0)) / 100.0
                time_saved_ms = query.total_elapsed_ms * improvement
            else:
                time_saved_ms = 0.0

            per_run = credits_saved_per_run(query.warehouse_size, time_saved_ms)
            monthly = round(per_run * query.executions_last_30d, 6)

            rows.append((
                run_id, run_date, query_id, query.query_hash,
                query.warehouse_name, query.warehouse_size,
                rec.issue_category, rec.diagnosis, rec.rewritten_query,
                "\n".join(rec.ddl_suggestions), rec.confidence,
                rec.expected_improvement_pct,
                bool(test.get("tested", False)), bool(test.get("results_match", False)),
                passed,
                int(test.get("original_ms", 0)), int(test.get("rewritten_ms", 0)),
                float(test.get("improvement_pct", 0.0)),
                query.executions_last_30d, per_run, monthly,
            ))
        return rows

    def run(self, run_date: str, run_id: str) -> int:
        rows = self.build_rows(run_date, run_id)
        if rows:
            self.snowflake.execute_many(INSERT_SQL, rows)
        total_monthly = sum(r[-1] for r in rows)
        logger.info(
            "Tracked %d results; estimated %.2f credits/month in savings",
            len(rows), total_monthly,
        )
        return len(rows)
