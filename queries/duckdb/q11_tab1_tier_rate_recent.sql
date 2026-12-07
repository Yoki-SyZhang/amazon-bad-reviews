-- q11  Dashboard overview, tiers: low-star rate of good / mid / bad products per category, in one month and in
--      the 6 months up to it
-- Question   How far apart are good and bad products in each of the 10 categories, recently? The page picks the
--            month (2023-03, the latest month with complete data; reviews from 2023-04 on were not all collected).
-- Data       gold/product_month from both data locations: products with >= 100 reviews (the ones with a tier),
--            one row = product x month
-- Rate       reviews in the window are added up first (sum of low-star / sum of reviews), so a month with more
--            reviews counts for more than a quiet one
-- Technique  aggregation to category x tier x month first (millions of rows -> a few thousand), then a RANGE
--            window over dates (INTERVAL 5 MONTH PRECEDING: a month with no reviews is skipped correctly),
--            ORDER BY with a CASE so tiers come out good, mid, bad
-- Check      n_reviews_6m at 2023-03 = a plain GROUP BY over 2022-10 to 2023-03 (see docs/numbers.md)
-- Runtime    see queries/README.md
WITH t AS (                         -- one row = category x tier x month
    SELECT category, tier, strptime(year_month || '-01', '%Y-%m-%d')::DATE AS month,
           sum(n_reviews)::BIGINT AS n_reviews, sum(n_low)::BIGINT AS n_low   -- a sum is int128; pandas needs int64
    FROM read_parquet(['{root}/gold/product_month/*.parquet',
                       '{root}/other_categories/gold/product_month/*.parquet'])
    GROUP BY ALL
),
w AS (                              -- add up the 6 months ending at each month
    SELECT *, sum(n_reviews) OVER six::BIGINT AS n_reviews_6m, sum(n_low) OVER six AS n_low_6m
    FROM t
    WINDOW six AS (PARTITION BY category, tier ORDER BY month
                   RANGE BETWEEN INTERVAL 5 MONTH PRECEDING AND CURRENT ROW)
)
SELECT category, tier, strftime(month, '%Y-%m') AS year_month,
       n_reviews                       AS n_reviews_1m,
       n_low                           AS n_low_1m,
       round(n_low / n_reviews, 4)     AS low_star_rate_1m,
       n_reviews_6m,
       round(n_low_6m / n_reviews_6m, 4) AS low_star_rate_6m
FROM w
ORDER BY month DESC, category, CASE tier WHEN 'good' THEN 1 WHEN 'mid' THEN 2 ELSE 3 END;
