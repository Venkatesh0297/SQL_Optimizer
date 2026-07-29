from sql_optimizer.models import Recommendation, SlowQuery
from sql_optimizer.models import TestResult as RewriteResult


def test_pruning_ratio(slow_query):
    assert abs(slow_query.pruning_ratio - 0.05) < 1e-9


def test_pruning_ratio_zero_partitions(slow_query):
    slow_query.partitions_total = 0
    assert slow_query.pruning_ratio == 1.0


def test_slow_query_roundtrip(slow_query):
    assert SlowQuery.from_dict(slow_query.to_dict()) == slow_query


def test_recommendation_from_dict_ignores_extra_keys():
    rec = Recommendation.from_dict(
        {"query_id": "q1", "issue_category": "SELECT_STAR", "diagnosis": "d",
         "rewritten_query": None, "unknown_field": 42}
    )
    assert rec.query_id == "q1"
    assert rec.ddl_suggestions == []


def test_improvement_and_passed():
    r = RewriteResult(query_id="q1", tested=True, results_match=True,
                      original_ms=10_000, rewritten_ms=4_000)
    assert r.improvement_pct == 60.0
    assert r.passed


def test_slower_rewrite_fails():
    r = RewriteResult(query_id="q1", tested=True, results_match=True,
                      original_ms=4_000, rewritten_ms=10_000)
    assert not r.passed


def test_mismatch_zeroes_improvement():
    r = RewriteResult(query_id="q1", tested=True, results_match=False,
                      original_ms=10_000, rewritten_ms=1_000)
    assert r.improvement_pct == 0.0
    assert not r.passed
