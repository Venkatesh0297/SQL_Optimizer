"""Daily orchestration: extract -> analyze -> test -> track.

Each stage invokes the corresponding Lambda so the Airflow workers stay thin.
A shared run_id (derived from the DAG run) ties the stages' S3 artifacts together.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta

from airflow import DAG
from airflow.providers.amazon.aws.operators.lambda_function import (
    LambdaInvokeFunctionOperator,
)

DEFAULT_ARGS = {
    "owner": "data-engineering",
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
}

PAYLOAD = json.dumps(
    {"run_date": "{{ ds }}", "run_id": "{{ ds_nodash }}_{{ dag_run.id }}"}
)


def invoke(task_id: str, function_name: str, timeout: int) -> LambdaInvokeFunctionOperator:
    return LambdaInvokeFunctionOperator(
        task_id=task_id,
        function_name=function_name,
        payload=PAYLOAD,
        invocation_type="RequestResponse",
        execution_timeout=timedelta(seconds=timeout),
    )


with DAG(
    dag_id="sql_optimizer",
    description="AI-powered Snowflake SQL optimizer",
    default_args=DEFAULT_ARGS,
    schedule="0 6 * * *",  # daily at 06:00 UTC, after nightly loads settle
    start_date=datetime(2026, 7, 1),
    catchup=False,
    max_active_runs=1,
    tags=["snowflake", "optimization", "bedrock"],
) as dag:
    extract = invoke("extract_slow_queries", "sql-optimizer-extract", 300)
    analyze = invoke("analyze_with_bedrock", "sql-optimizer-analyze", 900)
    test = invoke("test_rewrites", "sql-optimizer-test", 1800)
    track = invoke("track_savings", "sql-optimizer-track", 300)

    extract >> analyze >> test >> track
