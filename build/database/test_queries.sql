-- ============================================================
-- Day 3 — Test queries. Run after schema.sql, load_data.py
-- and seed_forecasts.sql:
--   psql $DATABASE_URL -f test_queries.sql
--
-- Each query says what it should return. If a number is
-- different, the load did not work — check load_data.py output.
-- ============================================================

-- Q1. Did all of Maharashtra dengue load?
-- Expected: 378 rows, 10,548 cases.
SELECT COUNT(*) AS maha_dengue_rows,
       SUM(cases) AS maha_dengue_cases
FROM cases_weekly
WHERE state_ut = 'Maharashtra' AND disease = 'Dengue';

-- Q2. How much Maharashtra dengue was in the last 52 weeks?
-- "Last 52 weeks" means the 52 weeks before the newest
-- Maharashtra dengue date (2022-05-16), so from 2021-05-17 onwards.
-- Weekly rows are counted, not district rows: weeks with no
-- reported outbreak do not appear in this table (they are 0).
-- Expected: 23 weekly rows, 459 cases.
SELECT COUNT(*) AS weekly_rows_last_52_weeks,
       SUM(weekly_cases) AS cases_last_52_weeks
FROM (
    SELECT date, SUM(cases) AS weekly_cases
    FROM cases_weekly
    WHERE state_ut = 'Maharashtra'
      AND disease = 'Dengue'
      AND date > (SELECT MAX(date) FROM cases_weekly
                  WHERE state_ut = 'Maharashtra' AND disease = 'Dengue')
                 - INTERVAL '52 weeks'
    GROUP BY date
) AS weekly;

-- Q3. Is the model comparison in the database?
-- Expected: 4 rows.
--   prophet  2021  MAE 14.1  RMSE 20.4
--   prophet  2022  MAE  5.9  RMSE  8.6
--   xgboost  2021  MAE 14.6  RMSE 21.4
--   xgboost  2022  MAE 17.4  RMSE 22.5
SELECT model, test_year, mae, rmse
FROM model_runs
ORDER BY model, test_year;

-- Q4. Weekly Maharashtra dengue for the whole of 2021.
-- Expected: 52 rows (one per Monday, 2021-01-04 to 2021-12-27),
-- 465 cases in total. Weeks with no report show 0 — this is
-- the same filled weekly series Day 1 used, so the numbers
-- must match the Day 1 notebook.
SELECT gs.week_start AS ds,
       COALESCE(SUM(c.cases), 0) AS y
FROM generate_series(DATE '2021-01-04', DATE '2021-12-27',
                     INTERVAL '1 week') AS gs(week_start)
LEFT JOIN cases_weekly c
       ON c.date = gs.week_start
      AND c.state_ut = 'Maharashtra'
      AND c.disease = 'Dengue'
GROUP BY gs.week_start
ORDER BY gs.week_start;
