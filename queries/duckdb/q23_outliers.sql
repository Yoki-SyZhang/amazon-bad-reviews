-- q23  EDA: outliers in price, reviews per day and review length, and whether they change the results
-- Question   Are there extreme values that could distort the tiers or the price bands?
--            Price: products priced near $0 or in the thousands. Reviews per day: days when one product gets
--            far more reviews than usual (a burst), and how those reviews differ. Length: empty and very long texts.
-- Data       gold/product_stats (one row = product) and silver/reviews (Beauty and Health), reading 5 of its
--            columns. One output row = category x measure, so both categories sit side by side.
-- Techniques GROUP BY on a cast to DATE, FILTER aggregates, quantile_cont, join of daily counts with the product
--            table, UNPIVOT of one wide row per category into (measure, value), then one column per category
-- Check      reviews summed over all product-days = reviews in gold/product_stats (check_reviews_diff must be 0)
-- Runtime    see queries/README.md
WITH p AS (                         -- one row = product
    SELECT category, parent_asin, price, n_reviews, tier
    FROM read_parquet('{root}/gold/product_stats/*.parquet')
),
d AS (                              -- one row = product x day
    SELECT category, parent_asin, ts::DATE AS review_day, count(*) AS n,
           count(*) FILTER (rating <= 2) AS n_low, count(*) FILTER (rating = 5) AS n_five,
           count(*) FILTER (verified_purchase) AS n_verified
    FROM read_parquet('{root}/silver/reviews/*/*.parquet', hive_partitioning = true)
    GROUP BY ALL
),
burst AS (                          -- products with at least one day of >= 50 reviews (above the 99.99th percentile)
    SELECT category, parent_asin, sum(n) FILTER (n >= 50) AS n_burst, sum(n) AS n_all
    FROM d GROUP BY ALL HAVING max(n) >= 50
),
price AS (
    SELECT category,
           count(*) AS price_products, count(price) AS price_products_with_price,
           median(price) AS price_median, quantile_cont(price, 0.99) AS price_p99, max(price) AS price_max,
           count(*) FILTER (price < 1) AS price_under_1,
           count(*) FILTER (price >= 1000) AS price_1000_plus,
           count(*) FILTER (tier IS NOT NULL AND (price < 1 OR price >= 1000)) AS price_extreme_tiered
    FROM p GROUP BY category
),
days AS (
    SELECT category,
           max(n) AS reviews_per_day_max, quantile_cont(n, 0.99) AS reviews_per_day_p99,
           count(*) FILTER (n >= 50) AS burst_days,
           sum(n) FILTER (n >= 50) / sum(n) AS burst_review_share,
           sum(n_low) FILTER (n >= 50) / sum(n) FILTER (n >= 50) AS burst_days_low_share,
           sum(n_low) FILTER (n < 50) / sum(n) FILTER (n < 50) AS burst_other_days_low_share,
           sum(n_five) FILTER (n >= 50) / sum(n) FILTER (n >= 50) AS burst_days_five_share,
           sum(n_five) FILTER (n < 50) / sum(n) FILTER (n < 50) AS burst_other_days_five_share,
           sum(n_verified) FILTER (n >= 50) / sum(n) FILTER (n >= 50) AS burst_days_verified_share,
           sum(n_verified) FILTER (n < 50) / sum(n) FILTER (n < 50) AS burst_other_days_verified_share,
           sum(n) AS n_reviews_days
    FROM d GROUP BY category
),
bp AS (                             -- burst products: how many, how much of their reviews, which tier
    SELECT b.category, count(*) AS burst_products,
           median(b.n_burst / b.n_all) AS burst_products_median_review_share_on_burst_days,
           count(p.tier) AS burst_products_tiered,
           count(*) FILTER (p.tier = 'good') / count(p.tier) AS burst_products_tiered_good_share
    FROM burst b JOIN p USING (category, parent_asin) GROUP BY b.category
),
txt AS (
    SELECT category, count(*) FILTER (text_len = 0) AS text_empty,
           median(text_len) AS text_len_median, quantile_cont(text_len, 0.99) AS text_len_p99,
           max(text_len) AS text_len_max
    FROM read_parquet('{root}/silver/reviews/*/*.parquet', hive_partitioning = true) GROUP BY category
),
wide AS (
    SELECT COLUMNS(* EXCLUDE (category, n_reviews_days))::DOUBLE, category,
           (days.n_reviews_days - (SELECT sum(n_reviews) FROM p WHERE p.category = price.category))::DOUBLE
               AS check_reviews_diff
    FROM price JOIN days USING (category) JOIN bp USING (category) JOIN txt USING (category)
)
SELECT measure,
       round(any_value(value) FILTER (category = 'Beauty_and_Personal_Care'), 3) AS beauty,
       round(any_value(value) FILTER (category = 'Health_and_Household'), 3) AS health
FROM (UNPIVOT wide ON COLUMNS(* EXCLUDE category) INTO NAME measure VALUE value)
GROUP BY measure
ORDER BY measure;
