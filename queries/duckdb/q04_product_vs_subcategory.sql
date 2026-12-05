-- q04  Q1 per product: which popular products are much worse than other products of the same kind, and why?
-- Question   Q1 at product level. q02 compares tiers; this names the products with the largest gap to their
--            subcategory, and the complaint their low-star reviews make most often.
-- Technique  window functions: avg() and count() OVER the subcategory put its average next to each product without a
--            GROUP BY + join back, percent_rank() gives the product's place in it; QUALIFY row_number() keeps the
--            top 10 per category; semi-join (IN) so only these products' tags are counted; UNPIVOT + arg_max()
--            picks the most common complaint
-- Filters    products with >= 100 reviews; the list needs >= 1,000 reviews and a subcategory of >= 30 products
-- Columns    gap = low_star_rate - subcat_rate; pct = share of the subcategory with a lower rate
--            top_tag / top_share = most common complaint and its share of the product's low-star reviews
-- Check      subcat_rate equals a plain GROUP BY average of the same products
-- Runtime    see queries/README.md
WITH p AS (                         -- one row per product, with its subcategory's numbers alongside
    SELECT category, subcat, parent_asin, left(title, 45) AS title, n_reviews, low_star_rate,
           avg(low_star_rate) OVER sub                                    AS subcat_rate,
           count(*) OVER sub                                              AS subcat_products,
           percent_rank() OVER (PARTITION BY category, subcat ORDER BY low_star_rate) AS pct
    FROM read_parquet('{root}/gold/product_stats/*.parquet')
    WHERE qualified
    WINDOW sub AS (PARTITION BY category, subcat)
),
worst AS (                          -- the 10 popular products per category furthest above their subcategory
    SELECT * FROM p
    WHERE n_reviews >= 1000 AND subcat_products >= 30
    QUALIFY row_number() OVER (PARTITION BY category ORDER BY low_star_rate - subcat_rate DESC) <= 10
),
tags AS (                           -- tag counts for these products only
    SELECT category, parent_asin, count(*) AS n_low,
           sum(COLUMNS(* EXCLUDE (review_id, category, parent_asin, brand, tier, rating, year_month)))
    FROM read_parquet('{root}/gold/review_tags/*/*.parquet', hive_partitioning = true)
    WHERE parent_asin IN (SELECT parent_asin FROM worst)
    GROUP BY category, parent_asin
),
top_tag AS (                        -- one row per product: its most common complaint
    SELECT category, parent_asin, arg_max(tag, n_tag) AS top_tag, max(n_tag) / any_value(n_low) AS top_share
    FROM (UNPIVOT tags ON COLUMNS(* EXCLUDE (category, parent_asin, n_low)) INTO NAME tag VALUE n_tag)
    GROUP BY category, parent_asin
)
SELECT split_part(w.category, '_', 1)          AS category,
       w.subcat, w.parent_asin, w.title, w.n_reviews,
       round(w.low_star_rate, 3)               AS low_star_rate,
       round(w.subcat_rate, 3)                 AS subcat_rate,
       round(w.low_star_rate - w.subcat_rate, 3) AS gap,
       round(w.pct, 3)                         AS pct,
       t.top_tag,
       round(t.top_share, 2)                   AS top_share
FROM worst w
JOIN top_tag t ON t.category = w.category AND t.parent_asin = w.parent_asin
ORDER BY w.category, gap DESC;
