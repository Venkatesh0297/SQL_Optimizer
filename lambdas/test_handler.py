"""Lambda: test stage. Payload: {"run_date": ..., "run_id": ...}"""

import logging

from sql_optimizer.tester import QueryTester

logging.getLogger().setLevel(logging.INFO)


def handler(event, context):
    run_date, run_id = event["run_date"], event["run_id"]
    key, count = QueryTester().run(run_date, run_id)
    return {"s3_key": key, "tested_count": count, "run_id": run_id}
