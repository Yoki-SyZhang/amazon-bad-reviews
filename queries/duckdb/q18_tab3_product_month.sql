-- q18  Dashboard product page: one product, every month: reviews, low-star rate, alert, complaints
-- Question   How has this product done month by month, is it in alert, and what do its low-star reviewers complain
--            about? The page picks the month and the window (1 or 6 months) and reads the rows it needs.
-- Inputs     {category} and {asin} (parent_asin): python queries/run_duckdb.py q18 --param category=... --param asin=...
-- Data       gold/product_month from both data locations (products with >= 100 reviews), gold/category_month for the
--            last month of data, gold/review_tags for the complaints (Beauty and Health only; NULL elsewhere)
-- Rows       one row = month, from the product's first review to the last month of data; months without reviews
--            are kept with 0, so every 6-month window is 6 rows
-- Columns    n_reviews, n_low, avg_rating   that month alone
--            rate_1m       low-star rate that month (NULL with no reviews)
--            n_6m, rate_6m the 6 months up to this one (this month included); rate_before = the 6 months before
--            in_alert      the same alert as the other pages: rate_6m - rate_before >= 0.10, both windows >= 30 reviews
--            complaint columns  that month's low-star reviews that make each complaint
-- Technique  generate_series for a month for every row, two ROWS windows, COLUMNS sum for every complaint at once
-- Check      tagged reviews per month = n_low (diff_low = 0 in Beauty and Health)
-- Runtime    see queries/README.md
WITH pm AS (
    SELECT strptime(year_month || '-01', '%Y-%m-%d')::DATE AS month, n_reviews, n_low, avg_rating
    FROM read_parquet(['{root}/gold/product_month/*.parquet',
                       '{root}/other_categories/gold/product_month/*.parquet'])
    WHERE category = '{category}' AND parent_asin = '{asin}'
),
last AS (                           -- the last month of data in this category
    SELECT strptime(max(year_month) || '-01', '%Y-%m-%d')::DATE AS month
    FROM read_parquet(['{root}/gold/category_month/*.parquet',
                       '{root}/other_categories/gold/category_month/*.parquet'])
    WHERE category = '{category}'
),
months AS (                         -- every month from the first review on
    SELECT unnest(generate_series((SELECT min(month) FROM pm), (SELECT month FROM last), INTERVAL 1 MONTH))::DATE AS month
),
m AS (
    SELECT months.month, coalesce(n_reviews, 0) AS n_reviews, coalesce(n_low, 0) AS n_low, avg_rating
    FROM months LEFT JOIN pm USING (month)
),
r AS (                              -- the two 6-month windows around each month
    SELECT *, sum(n_reviews) OVER recent AS n_6m, sum(n_low) OVER recent AS low_6m,
           sum(n_reviews) OVER before AS n_before, sum(n_low) OVER before AS low_before
    FROM m
    WINDOW recent AS (ORDER BY month ROWS BETWEEN 5 PRECEDING AND CURRENT ROW),
           before AS (ORDER BY month ROWS BETWEEN 11 PRECEDING AND 6 PRECEDING)
),
tags AS (                           -- complaints per month
    SELECT strptime(year_month || '-01', '%Y-%m-%d')::DATE AS month, count(*) AS n_tagged,
           sum(COLUMNS(* EXCLUDE (review_id, parent_asin, brand, tier, rating, year_month, category)))
    FROM read_parquet('{root}/gold/review_tags/*/*.parquet', hive_partitioning = true)
    WHERE category = '{category}' AND parent_asin = '{asin}'
    GROUP BY ALL
)
SELECT strftime(r.month, '%Y-%m') AS year_month, r.n_reviews, r.n_low, round(r.avg_rating, 2) AS avg_rating,
       round(r.n_low / nullif(r.n_reviews, 0), 4) AS rate_1m,
       r.n_6m::BIGINT AS n_6m, round(r.low_6m / nullif(r.n_6m, 0), 4) AS rate_6m,
       r.n_before::BIGINT AS n_before, round(r.low_before / nullif(r.n_before, 0), 4) AS rate_before,
       coalesce(r.n_6m >= 30 AND r.n_before >= 30 AND r.low_6m / r.n_6m - r.low_before / r.n_before >= 0.10, false)
           AS in_alert,
       CASE WHEN '{category}' IN ('Beauty_and_Personal_Care', 'Health_and_Household')
            THEN coalesce(g.n_tagged, 0) - r.n_low END AS diff_low,
       g.* EXCLUDE (month, n_tagged)
FROM r LEFT JOIN tags g USING (month)
ORDER BY r.month;
