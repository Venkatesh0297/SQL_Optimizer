-- Result tracking tables + reporting views. Run as SQL_OPTIMIZER_ROLE.
USE DATABASE ANALYTICS;
USE SCHEMA SQL_OPTIMIZER;

CREATE TABLE IF NOT EXISTS optimization_results (
    run_id                      VARCHAR NOT NULL,
    run_date                    DATE    NOT NULL,
    query_id                    VARCHAR NOT NULL,
    query_hash                  VARCHAR,
    warehouse_name              VARCHAR,
    warehouse_size              VARCHAR,
    issue_category              VARCHAR,
    diagnosis                   VARCHAR,
    rewritten_query             VARCHAR,
    ddl_suggestions             VARCHAR,
    confidence                  VARCHAR,
    expected_improvement_pct    FLOAT,
    tested                      BOOLEAN,
    results_match               BOOLEAN,
    passed                      BOOLEAN,
    original_ms                 NUMBER,
    rewritten_ms                NUMBER,
    measured_improvement_pct    FLOAT,
    executions_last_30d         NUMBER,
    credits_saved_per_run       FLOAT,
    credits_saved_monthly       FLOAT,
    created_at                  TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP()
);

-- Power BI: headline savings by day
CREATE OR REPLACE VIEW v_daily_savings AS
SELECT
    run_date,
    COUNT(*)                                        AS queries_analyzed,
    COUNT_IF(passed)                                AS fixes_validated,
    SUM(IFF(passed, credits_saved_monthly, 0))      AS est_monthly_credits_saved,
    AVG(IFF(passed, measured_improvement_pct, NULL)) AS avg_improvement_pct
FROM optimization_results
GROUP BY run_date;

-- Power BI: which problem classes dominate
CREATE OR REPLACE VIEW v_issue_breakdown AS
SELECT
    issue_category,
    COUNT(*)                                    AS occurrences,
    COUNT_IF(passed)                            AS validated_fixes,
    SUM(IFF(passed, credits_saved_monthly, 0))  AS est_monthly_credits_saved
FROM optimization_results
GROUP BY issue_category
ORDER BY est_monthly_credits_saved DESC;

-- Power BI: top individual wins, deduped to the latest run per query pattern
CREATE OR REPLACE VIEW v_top_wins AS
SELECT *
FROM optimization_results
QUALIFY ROW_NUMBER() OVER (PARTITION BY query_hash ORDER BY created_at DESC) = 1
ORDER BY credits_saved_monthly DESC;
