"""S3 landing zone for the pipeline. Each run writes date-partitioned JSONL.

Layout:
    s3://{bucket}/{prefix}/slow_queries/dt=2026-07-22/{run_id}.jsonl
    s3://{bucket}/{prefix}/recommendations/dt=2026-07-22/{run_id}.jsonl
    s3://{bucket}/{prefix}/test_results/dt=2026-07-22/{run_id}.jsonl
"""

from __future__ import annotations

import json
import logging
from typing import Any

import boto3

from .config import AwsConfig

logger = logging.getLogger(__name__)


class S3Store:
    def __init__(self, config: AwsConfig | None = None, client: Any = None):
        self.config = config or AwsConfig()
        self.client = client or boto3.client("s3", region_name=self.config.region)

    def _key(self, stage: str, run_date: str, run_id: str) -> str:
        return f"{self.config.s3_prefix}/{stage}/dt={run_date}/{run_id}.jsonl"

    def write_records(
        self, stage: str, run_date: str, run_id: str, records: list[dict[str, Any]]
    ) -> str:
        key = self._key(stage, run_date, run_id)
        body = "\n".join(json.dumps(r, default=str) for r in records)
        self.client.put_object(
            Bucket=self.config.s3_bucket,
            Key=key,
            Body=body.encode("utf-8"),
            ContentType="application/x-ndjson",
        )
        logger.info("Wrote %d records to s3://%s/%s", len(records), self.config.s3_bucket, key)
        return key

    def read_records(self, stage: str, run_date: str, run_id: str) -> list[dict[str, Any]]:
        key = self._key(stage, run_date, run_id)
        obj = self.client.get_object(Bucket=self.config.s3_bucket, Key=key)
        text = obj["Body"].read().decode("utf-8")
        return [json.loads(line) for line in text.splitlines() if line.strip()]
