"""Lambda: track stage. Payload: {"run_date": ..., "run_id": ...}"""

import logging

from sql_optimizer.tracker import SavingsTracker

logging.getLogger().setLevel(logging.INFO)


def handler(event, context):
    run_date, run_id = event["run_date"], event["run_id"]
    count = SavingsTracker().run(run_date, run_id)
    return {"tracked_count": count, "run_id": run_id}
