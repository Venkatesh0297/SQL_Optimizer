"""Stage 2 — LLM analysis of each slow query via AWS Bedrock (Claude)."""

from __future__ import annotations

import json
import logging

from anthropic import AnthropicBedrockMantle

from .config import AwsConfig
from .models import Recommendation, SlowQuery
from .prompts import RECOMMENDATION_SCHEMA, SYSTEM_PROMPT, build_user_prompt
from .s3_store import S3Store

logger = logging.getLogger(__name__)


class QueryAnalyzer:
    def __init__(self, config: AwsConfig | None = None, s3: S3Store | None = None, client=None):
        self.config = config or AwsConfig()
        self.s3 = s3 or S3Store(self.config)
        # Messages-API Bedrock endpoint; AWS credentials come from the environment.
        self.client = client or AnthropicBedrockMantle(aws_region=self.config.region)

    def analyze_query(self, query: SlowQuery) -> Recommendation:
        response = self.client.messages.create(
            model=self.config.bedrock_model_id,
            max_tokens=16000,
            thinking={"type": "adaptive"},
            system=[
                {
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            output_config={
                "format": {"type": "json_schema", "schema": RECOMMENDATION_SCHEMA}
            },
            messages=[{"role": "user", "content": build_user_prompt(query)}],
        )

        if response.stop_reason == "refusal":
            logger.warning("Model refused to analyze query %s", query.query_id)
            return Recommendation(
                query_id=query.query_id,
                issue_category="OTHER",
                diagnosis="Model declined to analyze this query.",
                rewritten_query=None,
                confidence="low",
            )

        text = next(b.text for b in response.content if b.type == "text")
        data = json.loads(text)
        return Recommendation(query_id=query.query_id, **data)

    def run(self, run_date: str, run_id: str) -> tuple[str, int]:
        """Read slow queries from S3, analyze each, write recommendations to S3."""
        records = self.s3.read_records("slow_queries", run_date, run_id)
        recommendations: list[dict] = []
        for record in records:
            query = SlowQuery.from_dict(record)
            try:
                rec = self.analyze_query(query)
            except Exception:
                logger.exception("Analysis failed for query %s", query.query_id)
                continue
            logger.info(
                "Query %s -> %s (confidence=%s, expected=%.0f%%)",
                query.query_id, rec.issue_category, rec.confidence,
                rec.expected_improvement_pct,
            )
            recommendations.append(rec.to_dict())

        key = self.s3.write_records("recommendations", run_date, run_id, recommendations)
        return key, len(recommendations)
