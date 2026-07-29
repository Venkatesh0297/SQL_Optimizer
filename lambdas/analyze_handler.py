"""Lambda: analyze stage (Bedrock). Payload: {"run_date": ..., "run_id": ...}

Note: give this function a generous timeout (10+ min) — each query is one
Bedrock call and a batch can contain up to MAX_QUERIES_PER_RUN of them.
"""

import logging

from sql_optimizer.analyzer import QueryAnalyzer

logging.getLogger().setLevel(logging.INFO)


def handler(event, context):
    run_date, run_id = event["run_date"], event["run_id"]
    key, count = QueryAnalyzer().run(run_date, run_id)
    return {"s3_key": key, "recommendation_count": count, "run_id": run_id}
