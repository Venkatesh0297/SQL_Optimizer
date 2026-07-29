import json
from types import SimpleNamespace
from unittest.mock import MagicMock

from sql_optimizer.analyzer import QueryAnalyzer
from sql_optimizer.config import AwsConfig


def _aws_config():
    return AwsConfig(region="us-east-1", s3_bucket="b", s3_prefix="p",
                     bedrock_model_id="anthropic.claude-opus-4-8")


def _response(stop_reason="end_turn", payload=None):
    block = SimpleNamespace(type="text", text=json.dumps(payload or {}))
    return SimpleNamespace(stop_reason=stop_reason, content=[block])


def test_analyze_query_parses_structured_output(slow_query):
    payload = {
        "issue_category": "LOCAL_DISK_SPILLING",
        "diagnosis": "The join spills to local disk.",
        "rewritten_query": "SELECT 1 AS x",
        "ddl_suggestions": [],
        "expected_improvement_pct": 40,
        "confidence": "high",
        "explanation": "Filtering earlier reduces the join input.",
    }
    client = MagicMock()
    client.messages.create.return_value = _response(payload=payload)

    analyzer = QueryAnalyzer(config=_aws_config(), s3=MagicMock(), client=client)
    rec = analyzer.analyze_query(slow_query)

    assert rec.query_id == slow_query.query_id
    assert rec.issue_category == "LOCAL_DISK_SPILLING"
    assert rec.rewritten_query == "SELECT 1 AS x"

    kwargs = client.messages.create.call_args.kwargs
    assert kwargs["model"] == "anthropic.claude-opus-4-8"
    assert kwargs["output_config"]["format"]["type"] == "json_schema"
    assert slow_query.query_text in kwargs["messages"][0]["content"]


def test_analyze_query_handles_refusal(slow_query):
    client = MagicMock()
    client.messages.create.return_value = _response(stop_reason="refusal")

    analyzer = QueryAnalyzer(config=_aws_config(), s3=MagicMock(), client=client)
    rec = analyzer.analyze_query(slow_query)

    assert rec.issue_category == "OTHER"
    assert rec.rewritten_query is None
    assert rec.confidence == "low"


def test_run_skips_failed_queries(slow_query):
    client = MagicMock()
    client.messages.create.side_effect = RuntimeError("bedrock down")
    s3 = MagicMock()
    s3.read_records.return_value = [slow_query.to_dict()]
    s3.write_records.return_value = "key"

    analyzer = QueryAnalyzer(config=_aws_config(), s3=s3, client=client)
    _, count = analyzer.run("2026-07-22", "run1")

    assert count == 0
    s3.write_records.assert_called_once_with("recommendations", "2026-07-22", "run1", [])
