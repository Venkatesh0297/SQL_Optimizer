"""Stage 3 — validate rewritten queries: same results, faster execution.

Safety model:
- Only SELECT statements are ever executed. DML rewrites (MERGE, INSERT, ...)
  are validated for parseability only and left for human review.
- Runs happen on a dedicated XS test warehouse with the result cache disabled
  and a hard statement timeout, so a bad rewrite can't burn credits.
- Correctness = identical row count + identical HASH_AGG(*) fingerprint.
"""

from __future__ import annotations

import logging
import time

import sqlglot
from sqlglot import exp

from .models import Recommendation, SlowQuery, TestResult
from .s3_store import S3Store
from .snowflake_client import SnowflakeClient

logger = logging.getLogger(__name__)

STATEMENT_TIMEOUT_S = 600

SESSION_SETUP = [
    "ALTER SESSION SET USE_CACHED_RESULT = FALSE",
    f"ALTER SESSION SET STATEMENT_TIMEOUT_IN_SECONDS = {STATEMENT_TIMEOUT_S}",
]


def is_select(sql: str) -> bool:
    try:
        parsed = sqlglot.parse_one(sql, dialect="snowflake")
    except sqlglot.errors.ParseError:
        return False
    return isinstance(parsed, (exp.Select, exp.Union))


def parses(sql: str) -> bool:
    try:
        sqlglot.parse_one(sql, dialect="snowflake")
        return True
    except sqlglot.errors.ParseError:
        return False


class QueryTester:
    def __init__(self, snowflake: SnowflakeClient | None = None, s3: S3Store | None = None):
        self.snowflake = snowflake or SnowflakeClient()
        self.s3 = s3 or S3Store()

    def _fingerprint(self, cur, sql: str) -> tuple[int, str, int]:
        """Return (row_count, hash_agg, elapsed_ms) for a SELECT statement."""
        wrapped = f"SELECT COUNT(*) AS n, HASH_AGG(*) AS fp FROM ({sql})"
        start = time.monotonic()
        cur.execute(wrapped)
        row = cur.fetchone()
        elapsed_ms = int((time.monotonic() - start) * 1000)
        return int(row[0]), str(row[1]), elapsed_ms

    def test_rewrite(self, query: SlowQuery, rec: Recommendation) -> TestResult:
        rewritten = rec.rewritten_query
        if not rewritten:
            return TestResult(query_id=query.query_id, tested=False,
                              error="No rewritten query (DDL-only recommendation)")

        if not parses(rewritten):
            return TestResult(query_id=query.query_id, tested=False,
                              error="Rewritten query failed to parse")

        if not (is_select(query.query_text) and is_select(rewritten)):
            # DML rewrites are never auto-executed — human review required.
            return TestResult(query_id=query.query_id, tested=False,
                              error="Non-SELECT statement; requires manual validation")

        try:
            with self.snowflake.connection() as conn:
                cur = conn.cursor()
                for stmt in SESSION_SETUP:
                    cur.execute(stmt)
                if query.database_name:
                    cur.execute(f'USE DATABASE "{query.database_name}"')
                if query.schema_name:
                    cur.execute(f'USE SCHEMA "{query.schema_name}"')

                orig_n, orig_fp, orig_ms = self._fingerprint(cur, query.query_text)
                new_n, new_fp, new_ms = self._fingerprint(cur, rewritten)
        except Exception as e:  # noqa: BLE001 — record failure, keep pipeline going
            logger.warning("Test execution failed for %s: %s", query.query_id, e)
            return TestResult(query_id=query.query_id, tested=False, error=str(e))

        matches = (orig_n == new_n) and (orig_fp == new_fp)
        return TestResult(
            query_id=query.query_id,
            tested=True,
            results_match=matches,
            original_ms=orig_ms,
            rewritten_ms=new_ms,
            error=None if matches else "Result mismatch between original and rewrite",
        )

    def run(self, run_date: str, run_id: str) -> tuple[str, int]:
        queries = {
            r["query_id"]: SlowQuery.from_dict(r)
            for r in self.s3.read_records("slow_queries", run_date, run_id)
        }
        recs = [
            Recommendation.from_dict(r)
            for r in self.s3.read_records("recommendations", run_date, run_id)
        ]

        results = []
        for rec in recs:
            query = queries.get(rec.query_id)
            if query is None:
                continue
            result = self.test_rewrite(query, rec)
            logger.info(
                "Test %s: tested=%s match=%s improvement=%.1f%%",
                rec.query_id, result.tested, result.results_match, result.improvement_pct,
            )
            results.append(result.to_dict())

        key = self.s3.write_records("test_results", run_date, run_id, results)
        return key, len(results)
