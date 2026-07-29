# AI-Powered SQL Optimizer for Snowflake

Data engineers spend hours tuning slow Snowflake queries — finding missing cluster
keys, fixing bad joins, rewriting subqueries. This project does that review
automatically, every day: it pulls slow queries from Snowflake's `QUERY_HISTORY`
into S3, uses Claude (via AWS Bedrock) to diagnose each query and propose a
concrete fix, **tests the rewritten query for correctness and speed**, and tracks
credits saved per fix in Snowflake for a Power BI dashboard.

> Like having a senior engineer review every query 24/7.

**Tech stack:** Python · SQL · AWS (S3, Lambda, Bedrock) · Snowflake · Airflow · Power BI

## Architecture

```
                       ┌────────────────────────────── Airflow (daily 06:00 UTC) ─┐
                       │ extract  →  analyze  →  test  →  track                   │
                       └──────┬─────────┬──────────┬─────────┬────────────────────┘
                              ▼         ▼          ▼         ▼        (each stage = Lambda)
 Snowflake                 ┌─────────────────────────────────────┐
 QUERY_HISTORY  ──────────▶│  S3: slow_queries/ → recommendations/ → test_results/  (JSONL)
 (slow queries, stats)     └─────────────────────────────────────┘
                                        │
                                        ▼
                              AWS Bedrock (Claude Opus)
                     diagnosis + rewrite + DDL, structured JSON
                                        │
                                        ▼
                     Snowflake OPTIMIZER_WH (XS, isolated)
              run original vs rewrite: HASH_AGG parity + timing
                                        │
                                        ▼
                 ANALYTICS.SQL_OPTIMIZER.OPTIMIZATION_RESULTS
                     credits saved per fix → Power BI views
```

### Pipeline stages

| Stage | Module | What it does |
|---|---|---|
| **Extract** | `extractor.py` | Pulls the worst slow-query *patterns* (deduped by `query_parameterized_hash`, ranked by elapsed-time × frequency) from `ACCOUNT_USAGE.QUERY_HISTORY` with full execution stats (spilling, pruning, queueing), lands JSONL in S3. |
| **Analyze** | `analyzer.py` | Sends each query + stats to Claude on Bedrock with a Snowflake-tuning system prompt. Structured output (JSON schema) guarantees a parseable recommendation: issue category, diagnosis, rewritten SQL (or `null` if the fix is DDL-only), DDL suggestions, confidence. |
| **Test** | `tester.py` | SELECT rewrites are executed on an isolated XS warehouse (result cache off, hard timeout) and must produce an **identical `COUNT(*)` + `HASH_AGG(*)` fingerprint** to the original, and be faster. DML rewrites (MERGE etc.) are parse-checked only and flagged for human review. |
| **Track** | `tracker.py` | Writes everything to `OPTIMIZATION_RESULTS` and computes credits saved: `time_saved × credits/hr` for the production warehouse, extrapolated monthly via the pattern's 30-day execution count. |

## Repository layout

```
src/sql_optimizer/     core package (all pipeline logic)
lambdas/               thin AWS Lambda handlers, one per stage
airflow/dags/          daily orchestration DAG (invokes the Lambdas)
infra/template.yaml    AWS SAM template: S3 bucket + 4 Lambdas + IAM
sql/setup/             one-time Snowflake setup (role, warehouse, tables, views)
powerbi/               dashboard setup + DAX measures
tests/                 unit tests (no credentials needed)
```

## Setup

### 1. Snowflake

```sql
-- as ACCOUNTADMIN
!source sql/setup/01_snowflake_setup.sql   -- role, service user, XS warehouse, grants
!source sql/setup/02_tracking_tables.sql   -- results table + Power BI views
```

Grant the service role read access to the databases your slow queries touch
(commented template at the bottom of `01_snowflake_setup.sql`).

### 2. AWS

```bash
# Bedrock: enable Anthropic Claude model access in the AWS console (once per account)
cd infra && sam build && sam deploy --guided
```

Store Snowflake credentials in Secrets Manager and pass the ARN as
`SnowflakeSecretArn` during `sam deploy`.

### 3. Local development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env        # fill in credentials
pytest                      # unit tests, no credentials needed

python -m sql_optimizer.pipeline            # full run
python -m sql_optimizer.pipeline extract    # or one stage at a time
python -m sql_optimizer.pipeline analyze --run-id <id>
```

### 4. Airflow

Copy `airflow/dags/sql_optimizer_dag.py` into your DAGs folder. It needs the
`amazon` provider (`pip install apache-airflow-providers-amazon`) and an AWS
connection with permission to invoke the four Lambdas. Runs daily at 06:00 UTC.

### 5. Power BI

See [powerbi/README.md](powerbi/README.md) — connect to the
`V_DAILY_SAVINGS` / `V_ISSUE_BREAKDOWN` / `V_TOP_WINS` views and add the
provided DAX measures for $ savings.

## Safety design

- **Never executes DML.** Only SELECT rewrites are run; MERGE/INSERT/UPDATE
  suggestions are parse-validated and left for human review.
- **Isolated blast radius.** Testing happens on a dedicated XS auto-suspend
  warehouse with `STATEMENT_TIMEOUT_IN_SECONDS=600` and the result cache off.
- **Correctness before speed.** A rewrite only counts as a win if its result
  fingerprint matches the original exactly *and* it's measurably faster.
- **Self-exclusion.** All pipeline sessions set `QUERY_TAG='sql_optimizer'` and
  the extractor filters that tag out, so the tool never analyzes itself.
- **Conservative LLM contract.** The prompt instructs the model to return
  `rewritten_query: null` when it isn't confident the rewrite is semantically
  identical — those become DDL/manual suggestions instead of auto-tested fixes.

## Tuning

| Env var | Default | Meaning |
|---|---|---|
| `SLOW_QUERY_THRESHOLD_MS` | `60000` | Minimum elapsed time to be a candidate |
| `LOOKBACK_HOURS` | `24` | Extraction window |
| `MAX_QUERIES_PER_RUN` | `25` | Cap on Bedrock calls per day |
| `BEDROCK_MODEL_ID` | `anthropic.claude-opus-4-8` | Claude model on Bedrock |
