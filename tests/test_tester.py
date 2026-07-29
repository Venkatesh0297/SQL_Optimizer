from unittest.mock import MagicMock

from sql_optimizer.models import Recommendation
from sql_optimizer.tester import QueryTester, is_select, parses


def test_is_select():
    assert is_select("SELECT 1")
    assert is_select("WITH x AS (SELECT 1 AS a) SELECT * FROM x")
    assert not is_select("MERGE INTO t USING s ON t.id = s.id "
                         "WHEN MATCHED THEN UPDATE SET t.v = s.v")
    assert not is_select("not valid sql at all (((")


def test_parses():
    assert parses("SELECT a FROM b")
    assert not parses("SELEC a FRM b (((")


def _tester_with_cursor(fetch_results):
    """Build a QueryTester whose Snowflake cursor yields the given fetchone rows."""
    tester = QueryTester(snowflake=MagicMock(), s3=MagicMock())
    cursor = MagicMock()
    cursor.fetchone.side_effect = fetch_results
    conn = MagicMock()
    conn.cursor.return_value = cursor
    tester.snowflake.connection.return_value.__enter__ = MagicMock(return_value=conn)
    tester.snowflake.connection.return_value.__exit__ = MagicMock(return_value=False)
    return tester


def test_ddl_only_recommendation_not_executed(slow_query):
    tester = QueryTester(snowflake=MagicMock(), s3=MagicMock())
    rec = Recommendation(query_id=slow_query.query_id, issue_category="MISSING_CLUSTERING_KEY",
                         diagnosis="d", rewritten_query=None,
                         ddl_suggestions=["ALTER TABLE orders CLUSTER BY (order_date)"])
    result = tester.test_rewrite(slow_query, rec)
    assert not result.tested
    tester.snowflake.connection.assert_not_called()


def test_dml_rewrite_not_executed(slow_query):
    tester = QueryTester(snowflake=MagicMock(), s3=MagicMock())
    slow_query.query_text = "DELETE FROM t WHERE id IN (SELECT id FROM s)"
    rec = Recommendation(query_id=slow_query.query_id, issue_category="MERGE_CANDIDATE",
                         diagnosis="d",
                         rewritten_query="MERGE INTO t USING s ON t.id = s.id "
                                         "WHEN MATCHED THEN DELETE")
    result = tester.test_rewrite(slow_query, rec)
    assert not result.tested
    assert "manual validation" in result.error
    tester.snowflake.connection.assert_not_called()


def test_matching_rewrite_passes(slow_query):
    # original: 1200 rows, fp "xyz", then rewrite: same rows + fp
    tester = _tester_with_cursor([(1200, "xyz"), (1200, "xyz")])
    rec = Recommendation(query_id=slow_query.query_id, issue_category="INEFFICIENT_JOIN",
                         diagnosis="d", rewritten_query="SELECT 1 AS x")
    result = tester.test_rewrite(slow_query, rec)
    assert result.tested and result.results_match


def test_mismatched_rewrite_fails(slow_query):
    tester = _tester_with_cursor([(1200, "xyz"), (1100, "different")])
    rec = Recommendation(query_id=slow_query.query_id, issue_category="INEFFICIENT_JOIN",
                         diagnosis="d", rewritten_query="SELECT 1 AS x")
    result = tester.test_rewrite(slow_query, rec)
    assert result.tested and not result.results_match
    assert not result.passed
