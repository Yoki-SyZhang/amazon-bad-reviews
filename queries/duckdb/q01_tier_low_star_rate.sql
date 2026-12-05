-- q01  Ask it twice (1 of 2): low-star rate per product tier, computed in DuckDB and compared with Spark
-- Question   Background for Q1: how much more often do bad-tier products get 1-2 stars than good-tier ones?
-- Technique  aggregation over gold/product_month (one row = product x month), joined with Spark's own answer
--            (gold/_ask_twice_spark, written by spark/build_gold.py from silver/reviews, a different path)
-- Check      diff_reviews and diff_low must be 0 in every row
-- Runtime    see queries/README.md
WITH duck AS (                      -- side B: add up the monthly rows of every qualified product
    SELECT category, tier, sum(n_reviews) AS n_reviews, sum(n_low) AS n_low
    FROM read_parquet('{root}/gold/product_month/*.parquet')
    GROUP BY category, tier
),
spark AS (                          -- side A: Spark counted the same thing straight from the reviews
    SELECT category, tier, n_reviews, n_low
    FROM read_parquet('{root}/gold/_ask_twice_spark/*.parquet')
)
SELECT d.category, d.tier, d.n_reviews, d.n_low,
       round(d.n_low / d.n_reviews, 4) AS low_star_rate,
       d.n_reviews - s.n_reviews       AS diff_reviews,
       d.n_low - s.n_low               AS diff_low
FROM duck d
JOIN spark s ON s.category = d.category AND s.tier = d.tier
ORDER BY d.category, CASE d.tier WHEN 'good' THEN 1 WHEN 'mid' THEN 2 ELSE 3 END;
