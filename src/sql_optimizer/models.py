"""Dataclasses passed between pipeline stages. All are JSON-serializable."""

from __future__ import annotations

from dataclasses import dataclass, asdict, field
from enum import Enum
from typing import Any


class IssueCategory(str, Enum):
    MISSING_CLUSTERING_KEY = "MISSING_CLUSTERING_KEY"
    INEFFICIENT_JOIN = "INEFFICIENT_JOIN"
    SUBQUERY_REWRITE = "SUBQUERY_REWRITE"
    FULL_TABLE_SCAN = "FULL_TABLE_SCAN"
    LOCAL_DISK_SPILLING = "LOCAL_DISK_SPILLING"
    REMOTE_DISK_SPILLING = "REMOTE_DISK_SPILLING"
    MERGE_CANDIDATE = "MERGE_CANDIDATE"
    SELECT_STAR = "SELECT_STAR"
    CARTESIAN_PRODUCT = "CARTESIAN_PRODUCT"
    WAREHOUSE_SIZING = "WAREHOUSE_SIZING"
    OTHER = "OTHER"


@dataclass
class SlowQuery:
    """One slow query pulled from SNOWFLAKE.ACCOUNT_USAGE.QUERY_HISTORY."""

    query_id: str
    query_hash: str
    query_text: str
    database_name: str | None
    schema_name: str | None
    warehouse_name: str
    warehouse_size: str
    user_name: str
    total_elapsed_ms: int
    execution_time_ms: int
    compilation_time_ms: int
    queued_overload_ms: int
    bytes_scanned: int
    bytes_spilled_local: int
    bytes_spilled_remote: int
    partitions_scanned: int
    partitions_total: int
    rows_produced: int
    executions_last_30d: int  # how often this query pattern runs (for savings math)
    start_time: str

    @property
    def pruning_ratio(self) -> float:
        """Fraction of micro-partitions skipped. Low values suggest bad clustering."""
        if self.partitions_total == 0:
            return 1.0
        return 1.0 - (self.partitions_scanned / self.partitions_total)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "SlowQuery":
        return cls(**{k: d[k] for k in cls.__dataclass_fields__})


@dataclass
class Recommendation:
    """LLM-produced optimization suggestion for one slow query."""

    query_id: str
    issue_category: str
    diagnosis: str
    rewritten_query: str | None  # None when the fix is DDL-only (e.g. cluster key)
    ddl_suggestions: list[str] = field(default_factory=list)
    expected_improvement_pct: float = 0.0
    confidence: str = "medium"  # low | medium | high
    explanation: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Recommendation":
        return cls(**{k: d[k] for k in cls.__dataclass_fields__ if k in d})


@dataclass
class TestResult:
    """Outcome of running original vs. rewritten query on the test warehouse."""

    query_id: str
    tested: bool
    results_match: bool = False
    original_ms: int = 0
    rewritten_ms: int = 0
    error: str | None = None

    @property
    def improvement_pct(self) -> float:
        if self.original_ms <= 0 or not self.results_match:
            return 0.0
        return round(100.0 * (self.original_ms - self.rewritten_ms) / self.original_ms, 2)

    @property
    def passed(self) -> bool:
        return self.tested and self.results_match and self.rewritten_ms < self.original_ms

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["improvement_pct"] = self.improvement_pct
        d["passed"] = self.passed
        return d
