-- q15  Dashboard complaints page, alerts: the products in alert with the largest rise in low-star reviews, and why
-- Question   Which products are getting worse right now, by how much, and why? The page picks the category and
--            month: 1 month = the 10 products with rank 1-10 that month; 6 months = the 10 largest extra_low among
--            the ranked rows in the window (a product in that top 10 is always in the top 10 of the month of its
--            largest extra_low, so ranking every month is enough).
-- Ranking    extra_low = rise x reviews in the last 6 months: how many more low-star reviews the product got than
--            if its rate had stayed at the level of the 6 months before. Ranking by the rise alone puts small
--            products first (a product with 40 reviews jumps easily); this ranks by how many customers it hurt.
-- Rule       The same alert as the overview: the low-star rate over the last 6 months (this month included) is at
--            least 0.10 above the 6 months before; both windows need >= 30 reviews.
-- Data       gold/product_month from both data locations (products with >= 100 reviews), gold/product_stats for the
--            name, brand and subcategory, gold/review_tags for the complaints (Beauty and Health only; NULL elsewhere)
-- Rows       one row = product x month, for every product that is ever in a monthly top 10, from 11 months before
--            its first ranked month to 5 months after its last: rate_6m at every month draws its line. rank is NULL
--            in the months the product is not in the top 10. n_1m / low_1m and the complaint columns (one per
--            complaint, low-star reviews that month that make it; NULL outside Beauty and Health): that month
--            alone, so the page can add up any window and pick the top complaints in it.
-- Technique  two RANGE windows over dates, QUALIFY row_number() for the top 10, semi-join (IN) so only the ranked
--            products' tags are read, COLUMNS sum for every complaint at once
-- Check      ranked rows per category x month = min(10, products_alert in q12); in Beauty and Health, tagged reviews
--            per product x month (n_tagged) = low_1m
-- Runtime    see queries/README.md
WITH m AS (
    SELECT category, parent_asin, strptime(year_month || '-01', '%Y-%m-%d')::DATE AS month, n_reviews, n_low
    FROM read_parquet(['{root}/gold/product_month/*.parquet',
                       '{root}/other_categories/gold/product_month/*.parquet'])
),
r AS (                              -- the two windows around each product x month
    SELECT category, parent_asin, month, n_reviews AS n_1m, n_low AS low_1m,
           sum(n_reviews) OVER recent AS n_6m, sum(n_low) OVER recent AS low_6m,
           sum(n_reviews) OVER before AS n_before, sum(n_low) OVER before AS low_before,
           low_6m / n_6m AS rate_6m, low_before / n_before AS rate_before, rate_6m - rate_before AS rise,
           rise * n_6m AS extra_low
    FROM m
    WINDOW recent AS (PARTITION BY category, parent_asin ORDER BY month
                      RANGE BETWEEN INTERVAL 5 MONTH PRECEDING AND CURRENT ROW),
           before AS (PARTITION BY category, parent_asin ORDER BY month
                      RANGE BETWEEN INTERVAL 11 MONTH PRECEDING AND INTERVAL 6 MONTH PRECEDING)
),
top AS (                            -- the 10 products in alert with the most extra low-star reviews, per category x month
    SELECT category, parent_asin, month,
           row_number() OVER (PARTITION BY category, month ORDER BY extra_low DESC, rise DESC) AS rank
    FROM r
    WHERE n_6m >= 30 AND n_before >= 30 AND rise >= 0.10
    QUALIFY rank <= 10
),
span AS (                           -- months to draw for each product
    SELECT category, parent_asin, min(month) - INTERVAL 11 MONTH AS first_m, max(month) + INTERVAL 5 MONTH AS last_m
    FROM top GROUP BY ALL
),
tags AS (                           -- complaints per product x month, only for the ranked products
    SELECT category, parent_asin, strptime(year_month || '-01', '%Y-%m-%d')::DATE AS month, count(*) AS n_tagged,
           sum(COLUMNS(* EXCLUDE (review_id, parent_asin, brand, tier, rating, year_month, category)))
    FROM read_parquet('{root}/gold/review_tags/*/*.parquet', hive_partitioning = true)
    WHERE parent_asin IN (SELECT parent_asin FROM top)
    GROUP BY ALL
)
SELECT r.category, strftime(r.month, '%Y-%m') AS year_month, r.parent_asin, left(s.title, 60) AS title, s.brand, s.subcat,
       r.n_1m, r.low_1m, r.n_6m::BIGINT AS n_6m, round(r.rate_before, 4) AS rate_before, round(r.rate_6m, 4) AS rate_6m,
       round(r.rise, 4) AS rise, round(r.extra_low, 1) AS extra_low, t.rank,
       g.* EXCLUDE (category, parent_asin, month)
FROM r
JOIN span sp   ON sp.category = r.category AND sp.parent_asin = r.parent_asin
              AND r.month BETWEEN sp.first_m AND sp.last_m
LEFT JOIN top t  ON t.category = r.category AND t.parent_asin = r.parent_asin AND t.month = r.month
LEFT JOIN tags g ON g.category = r.category AND g.parent_asin = r.parent_asin AND g.month = r.month
LEFT JOIN read_parquet(['{root}/gold/product_stats/*.parquet',
                        '{root}/other_categories/gold/product_stats/*.parquet']) s
       ON s.category = r.category AND s.parent_asin = r.parent_asin
ORDER BY r.category, r.parent_asin, r.month;
