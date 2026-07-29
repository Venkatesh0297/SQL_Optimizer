# Power BI Dashboard — SQL Optimizer

The dashboard reads the reporting views in `ANALYTICS.SQL_OPTIMIZER` (created by
`sql/setup/02_tracking_tables.sql`).

## Connect

1. Power BI Desktop → **Get Data → Snowflake**.
2. Server: `<account>.snowflakecomputing.com`, Warehouse: `OPTIMIZER_WH`.
3. Import mode (daily refresh) is fine — the views are tiny. Select:
   - `V_DAILY_SAVINGS`
   - `V_ISSUE_BREAKDOWN`
   - `V_TOP_WINS`

## Suggested pages

**1. Executive summary**
- Card: total estimated monthly credits saved (`SUM(est_monthly_credits_saved)` from `V_DAILY_SAVINGS`)
- Card: dollar equivalent (see measure below)
- Line chart: `est_monthly_credits_saved` by `run_date` (cumulative)
- Card: validated fixes vs. queries analyzed (fix rate)

**2. Issue analysis**
- Bar chart: `V_ISSUE_BREAKDOWN` — occurrences by `issue_category`
- Bar chart: credits saved by `issue_category`

**3. Top wins (drill-through)**
- Table from `V_TOP_WINS`: query hash, issue, measured improvement %, credits/month,
  confidence, diagnosis. Add `rewritten_query` and `ddl_suggestions` as tooltip
  or drill-through detail for engineers to action.

## DAX measures

```dax
Credit Price = 3.00  // $/credit — adjust to your Snowflake contract

Monthly $ Saved =
    SUMX ( V_DAILY_SAVINGS, V_DAILY_SAVINGS[EST_MONTHLY_CREDITS_SAVED] ) * [Credit Price]

Fix Rate % =
    DIVIDE (
        SUM ( V_DAILY_SAVINGS[FIXES_VALIDATED] ),
        SUM ( V_DAILY_SAVINGS[QUERIES_ANALYZED] )
    )

Avg Improvement % =
    AVERAGE ( V_DAILY_SAVINGS[AVG_IMPROVEMENT_PCT] )
```

## Refresh

Schedule the dataset refresh shortly after the Airflow DAG completes
(DAG runs 06:00 UTC daily → refresh at 07:00 UTC).
