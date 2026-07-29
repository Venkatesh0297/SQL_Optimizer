"""Lambda: extract stage. Triggered by Airflow (or EventBridge) with:
    {"run_date": "2026-07-22", "run_id": "abc123"}
"""

import logging

from sql_optimizer.extractor import QueryExtractor

logging.getLogger().setLevel(logging.INFO)


def handler(event, context):
    run_date, run_id = event["run_date"], event["run_id"]
    key, count = QueryExtractor().run(run_date, run_id)
    return {"s3_key": key, "query_count": count, "run_id": run_id}
