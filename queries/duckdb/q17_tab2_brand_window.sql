-- q17  Dashboard complaints page, brands: the 10 brands with the highest low-star rate per category, month and window
-- Question   Which brands do worst in the chosen category right now, are they getting worse, and what do their
--            customers complain about? The page picks the category, the month and the window (1 or 6 months).
-- Data       gold/product_month from both data locations (products with >= 100 reviews, the same products as the
--            subcategory lines), gold/product_stats for the brand, gold/review_tags for the complaints (Beauty and
--            Health only; NULL elsewhere)
-- Filters    brand names lower-cased and trimmed; empty, "generic", "unbranded" and similar dropped. A brand needs
--            >= 3 products and, in the window, >= 100 reviews per month on average (1 month: 100, 6 months: 600).
-- Columns    months     1 or 6 (the window); rate / n_reviews / n_low: in the window ending at year_month
--            change     rate minus the rate in the same window 6 months earlier (1 month: the month 6 months before;
--                       6 months: the 6 months before); NULL when that window is below the review minimum
--            complaint columns  low-star reviews in the window that make each complaint (NULL outside Beauty and
--                       Health), so the page can pick the top 3
-- Technique  range join of every month with the months up to it, FILTER to add up the window and the window 6 months
--            earlier in one pass, QUALIFY row_number() for the top 10, a second range join + COLUMNS sum for the
--            complaints of each ranked brand in its window
-- Check      low-star reviews found in gold/review_tags in the window = n_low from product_month (diff_low = 0)
-- Runtime    see queries/README.md
WITH pm AS (
    SELECT category, parent_asin, strptime(year_month || '-01', '%Y-%m-%d')::DATE AS month, n_reviews, n_low
    FROM read_parquet(['{root}/gold/product_month/*.parquet',
                       '{root}/other_categories/gold/product_month/*.parquet'])
),
ps AS (                             -- products with >= 100 reviews and a real brand
    SELECT category, parent_asin, brand, lower(trim(brand)) AS brand_key
    FROM read_parquet(['{root}/gold/product_stats/*.parquet',
                       '{root}/other_categories/gold/product_stats/*.parquet'])
    WHERE n_reviews >= 100
      AND coalesce(lower(trim(brand)), '') NOT IN ('', 'generic', 'unbranded', 'unknown', 'n/a', 'na', 'none')
),
brands AS (                         -- brands with >= 3 such products
    SELECT category, brand_key, mode(brand) AS brand, count(*) AS n_products
    FROM ps GROUP BY ALL HAVING count(*) >= 3
),
bm AS (                             -- one row = brand x month
    SELECT pm.category, ps.brand_key, pm.month, sum(pm.n_reviews) AS n_reviews, sum(pm.n_low) AS n_low
    FROM pm JOIN ps USING (category, parent_asin)
    WHERE (ps.category, ps.brand_key) IN (SELECT (category, brand_key) FROM brands)
    GROUP BY ALL
),
ends AS (                           -- every month a window can end in, with both window lengths
    SELECT DISTINCT category, month, w.months FROM pm, (VALUES (1), (6)) w(months)
),
win AS (                            -- this window and the same window 6 months earlier, per brand
    SELECT e.category, e.month, e.months, b.brand_key,
           sum(b.n_reviews) FILTER (WHERE b.month > e.month - to_months(e.months))           AS n_reviews,
           sum(b.n_low)     FILTER (WHERE b.month > e.month - to_months(e.months))           AS n_low,
           sum(b.n_reviews) FILTER (WHERE b.month <= e.month - to_months(6))                 AS n_prev,
           sum(b.n_low)     FILTER (WHERE b.month <= e.month - to_months(6))                 AS low_prev
    FROM ends e JOIN bm b ON b.category = e.category
                         AND b.month > e.month - to_months(6 + e.months) AND b.month <= e.month
                         AND (b.month > e.month - to_months(e.months) OR b.month <= e.month - to_months(6))
    GROUP BY ALL
    HAVING n_reviews >= 100 * e.months
),
top AS (                            -- the 10 brands with the highest low-star rate
    SELECT *, n_low / n_reviews AS rate,
           CASE WHEN n_prev >= 100 * months THEN rate - low_prev / n_prev END AS change,
           row_number() OVER (PARTITION BY category, month, months ORDER BY rate DESC, n_reviews DESC) AS rank
    FROM win
    QUALIFY rank <= 10
),
tags AS (                           -- complaints per brand x month (tagged reviews of products with >= 100 reviews)
    SELECT r.category, ps.brand_key, strptime(r.year_month || '-01', '%Y-%m-%d')::DATE AS month, count(*) AS n_tagged,
           sum(COLUMNS(r.* EXCLUDE (review_id, parent_asin, brand, tier, rating, year_month, category)))
    FROM read_parquet('{root}/gold/review_tags/*/*.parquet', hive_partitioning = true) r
    JOIN ps ON ps.category = r.category AND ps.parent_asin = r.parent_asin
    WHERE (ps.category, ps.brand_key) IN (SELECT (category, brand_key) FROM top)
    GROUP BY ALL
),
top_tags AS (                       -- each ranked brand's complaints added up over its window
    SELECT t.category, t.month, t.months, t.brand_key,
           sum(COLUMNS(g.* EXCLUDE (category, brand_key, month)))
    FROM top t JOIN tags g
      ON g.category = t.category AND g.brand_key = t.brand_key
     AND g.month > t.month - to_months(t.months) AND g.month <= t.month
    GROUP BY ALL
)
SELECT t.category, strftime(t.month, '%Y-%m') AS year_month, t.months, t.rank, b.brand, b.n_products,
       t.n_reviews::BIGINT AS n_reviews, t.n_low::BIGINT AS n_low, round(t.rate, 4) AS rate,
       round(t.change, 4) AS change, (g.n_tagged - t.n_low)::BIGINT AS diff_low,
       g.* EXCLUDE (category, month, months, brand_key, n_tagged)
FROM top t
JOIN brands b        ON b.category = t.category AND b.brand_key = t.brand_key
LEFT JOIN top_tags g ON g.category = t.category AND g.month = t.month AND g.months = t.months
                    AND g.brand_key = t.brand_key
ORDER BY t.month DESC, t.category, t.months, t.rank;
