"""Local CLI entrypoint — runs the full pipeline end to end.

Usage:
    python -m sql_optimizer.pipeline            # full run
    python -m sql_optimizer.pipeline extract    # single stage
"""

from __future__ import annotations

import argparse
import logging
import sys
import uuid
from datetime import date

from .analyzer import QueryAnalyzer
from .extractor import QueryExtractor
from .tester import QueryTester
from .tracker import SavingsTracker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("sql_optimizer.pipeline")

STAGES = ("extract", "analyze", "test", "track")


def run(stage: str | None, run_date: str, run_id: str) -> None:
    stages = STAGES if stage is None else (stage,)
    for s in stages:
        logger.info("=== Stage: %s (run_id=%s) ===", s, run_id)
        if s == "extract":
            _, n = QueryExtractor().run(run_date, run_id)
            if n == 0:
                logger.info("No slow queries found — nothing else to do.")
                return
        elif s == "analyze":
            QueryAnalyzer().run(run_date, run_id)
        elif s == "test":
            QueryTester().run(run_date, run_id)
        elif s == "track":
            SavingsTracker().run(run_date, run_id)


def main() -> int:
    parser = argparse.ArgumentParser(description="AI-powered SQL optimizer for Snowflake")
    parser.add_argument("stage", nargs="?", choices=STAGES, help="Run a single stage")
    parser.add_argument("--run-date", default=date.today().isoformat())
    parser.add_argument("--run-id", default=None, help="Reuse a run id (required for single stages)")
    args = parser.parse_args()

    if args.stage and args.stage != "extract" and not args.run_id:
        parser.error(f"--run-id is required when running the '{args.stage}' stage alone")

    run_id = args.run_id or uuid.uuid4().hex[:12]
    run(args.stage, args.run_date, run_id)
    logger.info("Done. run_id=%s", run_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
