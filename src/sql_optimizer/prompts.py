"""Prompt and output schema for the Bedrock analyzer."""

from __future__ import annotations

from .models import IssueCategory, SlowQuery

SYSTEM_PROMPT = """You are a senior Snowflake performance engineer reviewing slow queries \
found in QUERY_HISTORY. For each query you receive its text plus execution statistics.

Diagnose the single most impactful performance problem and propose one concrete fix.

Guidance for interpreting the statistics:
- pruning_ratio near 0 with large partitions_total -> poor micro-partition pruning; \
consider a clustering key on the filter/join columns, or rewrite the predicate to be prunable.
- bytes_spilled_local > 0 -> memory pressure; reduce data early (project fewer columns, \
pre-aggregate, filter earlier) before suggesting a bigger warehouse.
- bytes_spilled_remote > 0 -> severe memory pressure; restructure the query, or as a last \
resort suggest a warehouse size increase.
- rows_produced vastly smaller than bytes_scanned implies late filtering or SELECT *.
- Correlated subqueries usually rewrite well as CTEs with window functions or joins.
- DELETE-then-INSERT patterns and multi-statement upserts should become a single MERGE.
- queued_overload_ms high -> warehouse concurrency problem, not a query problem.

Rules for the rewritten query:
- It MUST return exactly the same rows and columns as the original (same names, same order).
- Preserve the original dialect (Snowflake SQL). Keep table references fully qualified as given.
- If the best fix is DDL-only (e.g. adding a clustering key) or a warehouse change, set \
rewritten_query to null and put the DDL in ddl_suggestions.
- Never invent table or column names that do not appear in the query text.
- Be conservative: if you are not confident the rewrite is semantically identical, \
set rewritten_query to null and explain the manual fix instead."""

# Structured-output JSON schema the model must satisfy.
RECOMMENDATION_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "issue_category": {
            "type": "string",
            "enum": [c.value for c in IssueCategory],
            "description": "The single most impactful problem class.",
        },
        "diagnosis": {
            "type": "string",
            "description": "One-paragraph diagnosis grounded in the provided statistics.",
        },
        "rewritten_query": {
            "type": ["string", "null"],
            "description": "Semantically identical, faster SQL — or null if the fix is DDL-only.",
        },
        "ddl_suggestions": {
            "type": "array",
            "items": {"type": "string"},
            "description": "DDL statements such as ALTER TABLE ... CLUSTER BY (...).",
        },
        "expected_improvement_pct": {
            "type": "number",
            "description": "Estimated elapsed-time reduction, 0-100.",
        },
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
        "explanation": {
            "type": "string",
            "description": "Why the fix works, written for a data engineer.",
        },
    },
    "required": [
        "issue_category",
        "diagnosis",
        "rewritten_query",
        "ddl_suggestions",
        "expected_improvement_pct",
        "confidence",
        "explanation",
    ],
    "additionalProperties": False,
}


def build_user_prompt(query: SlowQuery) -> str:
    gb_scanned = query.bytes_scanned / 1e9
    return f"""Analyze this slow Snowflake query.

<query_text>
{query.query_text}
</query_text>

<execution_stats>
warehouse: {query.warehouse_name} ({query.warehouse_size})
total_elapsed_ms: {query.total_elapsed_ms}
execution_time_ms: {query.execution_time_ms}
compilation_time_ms: {query.compilation_time_ms}
queued_overload_ms: {query.queued_overload_ms}
bytes_scanned: {query.bytes_scanned} ({gb_scanned:.2f} GB)
bytes_spilled_local: {query.bytes_spilled_local}
bytes_spilled_remote: {query.bytes_spilled_remote}
partitions_scanned: {query.partitions_scanned}
partitions_total: {query.partitions_total}
pruning_ratio: {query.pruning_ratio:.3f}
rows_produced: {query.rows_produced}
executions_last_30d: {query.executions_last_30d}
</execution_stats>

Return your recommendation."""
