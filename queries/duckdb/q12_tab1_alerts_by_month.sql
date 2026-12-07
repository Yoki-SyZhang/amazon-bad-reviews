-- q12  Dashboard overview, alerts: per category and month, how many products are in alert
-- Question   Is a category getting worse because many of its products are? Drawn under the monthly low-star
--            rate (q10). The page stops at 2023-03, the latest month with complete data.
-- Rule       The same rule as the backtest (q06), at the 10-point threshold: compare the last 6 months (this
--            month included) with the 6 months before them; alert when the low-star rate rose by >= 0.10.
--            Both windows need >= 30 reviews, otherwise the product cannot be judged that month.
-- Counting   Every month a product is in alert counts (4 months in a row = 4), so the chart shows how many
--            products have a red light that month. q06 counts only the first month, to judge each alert once.
--            As in q06, a product is judged in the months in which it has reviews.
--            products_alert_6m counts each product once if it was in alert in any of the 6 months up to the month
--            (the complaints page, 6-month window).
-- Data       gold/product_month from both data locations: products with >= 100 reviews, one row = product x month
-- Technique  two RANGE windows over dates (named WINDOW clauses), FILTER to count alerts in the same GROUP BY,
--            range join (BETWEEN) + count(DISTINCT) for the 6-month count
-- Check      2023-03 recomputed with a plain GROUP BY over the two date ranges per product (see docs/numbers.md)
-- Runtime    see queries/README.md
WITH m AS (
    SELECT category, parent_asin, strptime(year_month || '-01', '%Y-%m-%d')::DATE AS month, n_reviews, n_low
    FROM read_parquet(['{root}/gold/product_month/*.parquet',
                       '{root}/other_categories/gold/product_month/*.parquet'])
),
w AS (                              -- review and low-star counts in the two windows around each month
    SELECT category, parent_asin, month,
           sum(n_reviews) OVER recent AS recent_n, sum(n_low) OVER recent AS recent_low,
           sum(n_reviews) OVER before AS before_n, sum(n_low) OVER before AS before_low
    FROM m
    WINDOW recent AS (PARTITION BY category, parent_asin ORDER BY month
                      RANGE BETWEEN INTERVAL 5 MONTH PRECEDING AND CURRENT ROW),
           before AS (PARTITION BY category, parent_asin ORDER BY month
                      RANGE BETWEEN INTERVAL 11 MONTH PRECEDING AND INTERVAL 6 MONTH PRECEDING)
),
judged AS (                         -- months the rule can judge
    SELECT category, parent_asin, month, recent_low / recent_n - before_low / before_n >= 0.10 AS alert
    FROM w
    WHERE recent_n >= 30 AND before_n >= 30
),
g AS (                              -- one row = category x month
    SELECT category, month,
           count(*)                                      AS products_judged,
           count(*) FILTER (WHERE alert)                 AS products_alert,
           round(products_alert / products_judged, 4)    AS alert_share
    FROM judged
    GROUP BY category, month
),
six AS (                            -- products in alert in any of the 6 months up to each month, each counted once
    SELECT g.category, g.month, count(DISTINCT j.parent_asin) AS products_alert_6m
    FROM g JOIN judged j ON j.category = g.category AND j.alert
                        AND j.month BETWEEN g.month - INTERVAL 5 MONTH AND g.month
    GROUP BY ALL
)
SELECT g.category, strftime(g.month, '%Y-%m') AS year_month, g.products_judged, g.products_alert, g.alert_share,
       coalesce(six.products_alert_6m, 0) AS products_alert_6m
FROM g LEFT JOIN six USING (category, month)
ORDER BY g.month DESC, g.category;
