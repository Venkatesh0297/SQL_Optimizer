"""Central configuration, loaded from environment variables (.env supported)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


def _env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None:
        raise EnvironmentError(f"Missing required environment variable: {name}")
    return value


@dataclass(frozen=True)
class SnowflakeConfig:
    account: str = field(default_factory=lambda: _env("SNOWFLAKE_ACCOUNT"))
    user: str = field(default_factory=lambda: _env("SNOWFLAKE_USER"))
    password: str = field(default_factory=lambda: _env("SNOWFLAKE_PASSWORD"))
    role: str = field(default_factory=lambda: _env("SNOWFLAKE_ROLE", "SQL_OPTIMIZER_ROLE"))
    warehouse: str = field(default_factory=lambda: _env("SNOWFLAKE_WAREHOUSE", "OPTIMIZER_WH"))
    database: str = field(default_factory=lambda: _env("SNOWFLAKE_DATABASE", "ANALYTICS"))
    schema: str = field(default_factory=lambda: _env("SNOWFLAKE_SCHEMA", "SQL_OPTIMIZER"))


@dataclass(frozen=True)
class AwsConfig:
    region: str = field(default_factory=lambda: _env("AWS_REGION", "us-east-1"))
    s3_bucket: str = field(default_factory=lambda: _env("S3_BUCKET"))
    s3_prefix: str = field(default_factory=lambda: _env("S3_PREFIX", "sql-optimizer"))
    bedrock_model_id: str = field(
        default_factory=lambda: _env("BEDROCK_MODEL_ID", "anthropic.claude-opus-4-8")
    )


@dataclass(frozen=True)
class PipelineConfig:
    slow_query_threshold_ms: int = field(
        default_factory=lambda: int(_env("SLOW_QUERY_THRESHOLD_MS", "60000"))
    )
    lookback_hours: int = field(default_factory=lambda: int(_env("LOOKBACK_HOURS", "24")))
    max_queries_per_run: int = field(
        default_factory=lambda: int(_env("MAX_QUERIES_PER_RUN", "25"))
    )


# Snowflake credit consumption per hour by warehouse size (standard edition).
CREDITS_PER_HOUR: dict[str, float] = {
    "X-Small": 1.0,
    "Small": 2.0,
    "Medium": 4.0,
    "Large": 8.0,
    "X-Large": 16.0,
    "2X-Large": 32.0,
    "3X-Large": 64.0,
    "4X-Large": 128.0,
}
