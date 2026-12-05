-- q05  Q2, brand: in each subcategory, which brand has the highest low-star rate, and what do its reviews complain about?
-- Question   Q2 (brand). q03 covers item form, scent and price; this ranks brands against others in the same
--            subcategory.
-- Technique  GROUP BY + HAVING (brands big enough to judge), window count() to keep subcategories with enough brands,
--            QUALIFY row_number() = 1 (the worst brand per subcategory), join with the 8M tagged low-star reviews,
--            UNPIVOT + arg_max() for the most common complaint
-- Filters    brand names lower-cased and trimmed; empty, "generic", "unbranded" and similar dropped.
--            A brand needs >= 3 products and >= 1,000 reviews in the subcategory; a subcategory needs >= 10 such brands.
-- Columns    low_star_rate = the brand's low-star reviews / all its reviews in the subcategory (all its products)
--            subcat_rate = the same for the whole subcategory; times = low_star_rate / subcat_rate
--            top_tag / top_share = most common complaint and its share of the brand's low-star reviews
-- Check      n_low (from product_stats) = number of the brand's reviews found in gold/review_tags
-- Runtime    see queries/README.md
WITH p AS (                         -- every product with a known subcategory
    SELECT category, subcat, parent_asin, n_reviews, n_low, brand, lower(trim(brand)) AS brand_key
    FROM read_parquet('{root}/gold/product_stats/*.parquet')
    WHERE subcat <> 'Unknown'
),
subcats AS (                        -- whole-subcategory low-star rate, all products
    SELECT category, subcat, sum(n_low) / sum(n_reviews) AS subcat_rate FROM p GROUP BY category, subcat
),
brands AS (                         -- one row per category x subcategory x brand
    SELECT category, subcat, brand_key, mode(brand) AS brand, count(*) AS n_products,
           sum(n_reviews) AS n_reviews, sum(n_low) AS n_low, sum(n_low) / sum(n_reviews) AS low_star_rate
    FROM p
    WHERE coalesce(brand_key, '') NOT IN ('', 'generic', 'unbranded', 'unknown', 'n/a', 'na', 'none')
    GROUP BY category, subcat, brand_key
    HAVING count(*) >= 3 AND sum(n_reviews) >= 1000
),
worst AS (                          -- the worst brand of each subcategory that has >= 10 brands to compare
    SELECT *, count(*) OVER (PARTITION BY category, subcat) AS n_brands
    FROM brands
    QUALIFY count(*) OVER (PARTITION BY category, subcat) >= 10
        AND row_number() OVER (PARTITION BY category, subcat ORDER BY low_star_rate DESC) = 1
),
reviews AS (                        -- the tagged low-star reviews of these brands' products
    SELECT w.subcat, r.*
    FROM read_parquet('{root}/gold/review_tags/*/*.parquet', hive_partitioning = true) r
    JOIN p ON p.category = r.category AND p.parent_asin = r.parent_asin
    JOIN worst w ON w.category = p.category AND w.subcat = p.subcat AND w.brand_key = p.brand_key
),
tags AS (
    SELECT category, subcat, count(*) AS n_tagged,
           sum(COLUMNS(* EXCLUDE (subcat, review_id, category, parent_asin, brand, tier, rating, year_month)))
    FROM reviews
    GROUP BY category, subcat
),
top_tag AS (
    SELECT category, subcat, any_value(n_tagged) AS n_tagged,
           arg_max(tag, n_tag) AS top_tag, max(n_tag) / any_value(n_tagged) AS top_share
    FROM (UNPIVOT tags ON COLUMNS(* EXCLUDE (category, subcat, n_tagged)) INTO NAME tag VALUE n_tag)
    GROUP BY category, subcat
)
SELECT split_part(w.category, '_', 1)          AS category,
       w.subcat, w.n_brands, w.brand, w.n_products, w.n_reviews, w.n_low, t.n_tagged,
       round(w.low_star_rate, 3)               AS low_star_rate,
       round(s.subcat_rate, 3)                 AS subcat_rate,
       round(w.low_star_rate / s.subcat_rate, 1) AS times,
       t.top_tag,
       round(t.top_share, 2)                   AS top_share
FROM worst w
JOIN subcats s ON s.category = w.category AND s.subcat = w.subcat
JOIN top_tag t ON t.category = w.category AND t.subcat = w.subcat
ORDER BY w.category, times DESC;
