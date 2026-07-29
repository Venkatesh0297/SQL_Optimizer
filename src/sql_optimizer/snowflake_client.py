"""Thin wrapper around the Snowflake connector used by every stage."""

from __future__ import annotations

import logging
from contextlib import contextmanager
from typing import Any, Iterator

import snowflake.connector

from .config import SnowflakeConfig

logger = logging.getLogger(__name__)


class SnowflakeClient:
    def __init__(self, config: SnowflakeConfig | None = None):
        self.config = config or SnowflakeConfig()

    @contextmanager
    def connection(self) -> Iterator[snowflake.connector.SnowflakeConnection]:
        conn = snowflake.connector.connect(
            account=self.config.account,
            user=self.config.user,
            password=self.config.password,
            role=self.config.role,
            warehouse=self.config.warehouse,
            database=self.config.database,
            schema=self.config.schema,
            session_parameters={"QUERY_TAG": "sql_optimizer"},
        )
        try:
            yield conn
        finally:
            conn.close()

    def fetch_all(self, sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Run a query and return rows as dicts keyed by lowercase column name."""
        with self.connection() as conn:
            cur = conn.cursor(snowflake.connector.DictCursor)
            try:
                cur.execute(sql, params or {})
                return [{k.lower(): v for k, v in row.items()} for row in cur.fetchall()]
            finally:
                cur.close()

    def execute(self, sql: str, params: dict[str, Any] | None = None) -> None:
        with self.connection() as conn:
            cur = conn.cursor()
            try:
                cur.execute(sql, params or {})
            finally:
                cur.close()

    def execute_many(self, sql: str, rows: list[tuple]) -> None:
        with self.connection() as conn:
            cur = conn.cursor()
            try:
                cur.executemany(sql, rows)
            finally:
                cur.close()
