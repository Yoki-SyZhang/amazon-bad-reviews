-- q06  Q3: can a rise in a product's low-star rate warn early that the product is getting worse? (backtest)
-- Question   Q3. Products with >= 100 reviews (gold/product_month: one row = product x month with reviews).
-- Rule       Each month, compare the last 6 months (this month included) with the 6 months before them.
--            Alert when the low-star rate rose by >= threshold. Both windows need >= 30 reviews.
--            The rule uses only past months, so it could have run at the time.
-- Backtest   Hit = in the 6 months AFTER the alert, the rate is still >= 5 points above the "before" window.
--            base_rate = the same outcome for months with no alert. lift = hit_rate / base_rate.
--            Only the first month of each run of alerts counts (a product alerting 4 months in a row = 1 alert).
--            Only months with >= 30 reviews in the following 6 months can be judged.
-- Technique  three RANGE windows over dates (INTERVAL n MONTH PRECEDING / FOLLOWING: months without reviews are
--            skipped correctly), named WINDOW clauses, CROSS JOIN with VALUES to try three thresholds in one run,
--            LAG to find where a run of alerts starts, FILTER to get hit and base rates in one aggregation
-- Check      0.05 alerts >= 0.10 alerts >= 0.15 alerts (a stricter rule fires less)
-- Runtime    see queries/README.md
WITH m AS (
    SELECT category, parent_asin, strptime(year_month || '-01', '%Y-%m-%d')::DATE AS month, n_reviews, n_low
    FROM read_parquet('{root}/gold/product_month/*.parquet')
),
w AS (                              -- review and low-star counts in the three windows around each month
    SELECT category, parent_asin, month,
           sum(n_reviews) OVER recent AS recent_n, sum(n_low) OVER recent AS recent_low,
           sum(n_reviews) OVER before AS before_n, sum(n_low) OVER before AS before_low,
           sum(n_reviews) OVER after  AS after_n,  sum(n_low) OVER after  AS after_low
    FROM m
    WINDOW recent AS (PARTITION BY category, parent_asin ORDER BY month
                      RANGE BETWEEN INTERVAL 5 MONTH PRECEDING AND CURRENT ROW),
           before AS (PARTITION BY category, parent_asin ORDER BY month
                      RANGE BETWEEN INTERVAL 11 MONTH PRECEDING AND INTERVAL 6 MONTH PRECEDING),
           after  AS (PARTITION BY category, parent_asin ORDER BY month
                      RANGE BETWEEN INTERVAL 1 MONTH FOLLOWING AND INTERVAL 6 MONTH FOLLOWING)
),
flags AS (                          -- months the rule can judge, once per threshold
    SELECT w.*, t.threshold,
           recent_low / recent_n - before_low / before_n >= t.threshold AS alert
    FROM w
    CROSS JOIN (VALUES (0.05), (0.10), (0.15)) AS t(threshold)
    WHERE recent_n >= 30 AND before_n >= 30
),
starts AS (                         -- an alert counts only in the month it starts
    SELECT *,
           alert AND NOT coalesce(lag(alert) OVER (PARTITION BY category, parent_asin, threshold ORDER BY month),
                                  false) AS alert_start,
           after_low / after_n - before_low / before_n >= 0.05 AS got_worse
    FROM flags
)
SELECT split_part(category, '_', 1)                           AS category,
       threshold,
       count(*) FILTER (WHERE alert_start)                      AS alerts,
       count(DISTINCT parent_asin) FILTER (WHERE alert_start)   AS products,
       round(avg(got_worse::int) FILTER (WHERE alert_start), 3) AS hit_rate,
       round(avg(got_worse::int) FILTER (WHERE NOT alert), 3)   AS base_rate,
       round(hit_rate / base_rate, 1)                           AS lift,
       count(*) FILTER (WHERE NOT alert)                        AS months_no_alert
FROM starts
WHERE after_n >= 30                 -- the outcome needs enough reviews afterwards
GROUP BY category, threshold
ORDER BY category, threshold;
