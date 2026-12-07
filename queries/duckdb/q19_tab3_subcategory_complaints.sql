-- q19  Dashboard product page: per subcategory and month, how many low-star reviews make each complaint
-- Question   Does this product get a complaint more often than the other products of its subcategory? The page adds
--            up the chosen window and draws the subcategory's share of each complaint next to the product's (q18).
-- Data       gold/review_tags (Beauty and Health only: the other categories have no tags), gold/product_stats for the
--            subcategory group (the same groups as the complaints page: subcategories with < 30 products of >= 100
--            reviews pooled into one). Only products with >= 100 reviews have a group, the same products as q18.
-- Columns    n_low      low-star reviews of the subcategory's products that month
--            complaint columns  how many of them make each complaint (NULL for the other category's complaints)
-- Technique  join with the product table, CASE to name the pooled group, COLUMNS sum for every complaint at once
-- Check      n_low = low-star reviews in q16 for the same subcategory x month (diff_low = 0)
-- Runtime    see queries/README.md
WITH ps AS (
    SELECT category, parent_asin,
           CASE tier_group WHEN '_pooled_small_subcats' THEN 'Other (small subcategories)' ELSE tier_group END AS subcat
    FROM read_parquet('{root}/gold/product_stats/*.parquet')
    WHERE tier_group IS NOT NULL
),
t AS (                              -- one row = category x subcategory x month
    SELECT r.category, ps.subcat, r.year_month, count(*) AS n_low,
           sum(COLUMNS(r.* EXCLUDE (review_id, parent_asin, brand, tier, rating, year_month, category)))
    FROM read_parquet('{root}/gold/review_tags/*/*.parquet', hive_partitioning = true) r
    JOIN ps ON ps.category = r.category AND ps.parent_asin = r.parent_asin
    GROUP BY ALL
),
pm AS (                             -- low-star reviews per subcategory x month from the product table, for the check
    SELECT pm.category, ps.subcat, pm.year_month, sum(pm.n_low) AS month_low
    FROM read_parquet('{root}/gold/product_month/*.parquet') pm
    JOIN ps ON ps.category = pm.category AND ps.parent_asin = pm.parent_asin
    GROUP BY ALL
)
SELECT t.category, t.subcat, t.year_month, t.n_low, (t.n_low - pm.month_low)::BIGINT AS diff_low,
       t.* EXCLUDE (category, subcat, year_month, n_low)
FROM t LEFT JOIN pm ON pm.category = t.category AND pm.subcat = t.subcat AND pm.year_month = t.year_month
ORDER BY t.category, t.subcat, t.year_month;
