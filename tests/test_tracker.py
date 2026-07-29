from unittest.mock import MagicMock

from sql_optimizer.models import Recommendation
from sql_optimizer.models import TestResult as RewriteResult
from sql_optimizer.tracker import SavingsTracker, credits_saved_per_run


def test_credits_math():
    # 1 hour saved on a Large warehouse (8 credits/hr) = 8 credits
    assert credits_saved_per_run("Large", 3_600_000) == 8.0
    # 30s saved on X-Small = 30/3600 credits
    assert abs(credits_saved_per_run("X-Small", 30_000) - 30 / 3600) < 1e-6
    # unknown size falls back to 1 credit/hr; negative clamps to 0
    assert credits_saved_per_run("Weird", 3_600_000) == 1.0
    assert credits_saved_per_run("Large", -5_000) == 0.0


def _s3_with(slow_query, rec, test_result):
    s3 = MagicMock()

    def read(stage, run_date, run_id):
        return {
            "slow_queries": [slow_query.to_dict()],
            "recommendations": [rec.to_dict()],
            "test_results": [test_result.to_dict()],
        }[stage]

    s3.read_records.side_effect = read
    return s3


def test_build_rows_passed_fix(slow_query):
    rec = Recommendation(query_id=slow_query.query_id, issue_category="INEFFICIENT_JOIN",
                         diagnosis="d", rewritten_query="SELECT 1 AS x")
    # 50% measured improvement on a 180s query running on a Large warehouse
    test_result = RewriteResult(query_id=slow_query.query_id, tested=True,
                                results_match=True, original_ms=10_000, rewritten_ms=5_000)

    tracker = SavingsTracker(snowflake=MagicMock(), s3=_s3_with(slow_query, rec, test_result))
    rows = tracker.build_rows("2026-07-22", "run1")

    assert len(rows) == 1
    row = rows[0]
    per_run, monthly = row[-2], row[-1]
    # 50% of 180s = 90s saved; Large = 8 credits/hr -> 0.2 credits per run
    assert abs(per_run - 0.2) < 1e-6
    # 60 executions in 30 days -> 12 credits/month
    assert abs(monthly - 12.0) < 1e-4


def test_build_rows_untested_fix_saves_nothing(slow_query):
    rec = Recommendation(query_id=slow_query.query_id,
                         issue_category="MISSING_CLUSTERING_KEY",
                         diagnosis="d", rewritten_query=None,
                         ddl_suggestions=["ALTER TABLE t CLUSTER BY (dt)"])
    test_result = RewriteResult(query_id=slow_query.query_id, tested=False,
                                error="No rewritten query")

    tracker = SavingsTracker(snowflake=MagicMock(), s3=_s3_with(slow_query, rec, test_result))
    rows = tracker.build_rows("2026-07-22", "run1")

    assert len(rows) == 1
    assert rows[0][-2] == 0.0 and rows[0][-1] == 0.0
