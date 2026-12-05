-- q03  Q2: which product attributes (item form, scent, price band) go with a high low-star rate?
-- Question   Q2. Products with >= 100 reviews only (the same products that have a tier).
-- Technique  GROUPING SETS (one pass groups by three different attributes), GROUPING() to name the attribute,
--            join with the category average, QUALIFY with two window ROW_NUMBERs (keep the 5 best and 5 worst)
-- Columns    n_products     products with this value; groups under 50 products are dropped
--            low_star_rate  average of the products' low-star rates (each product counts once)
--            gap            low_star_rate - the category's average
--            bad_share      share of these products in the bad tier. Tiers are cut within each subcategory, so 1/3
--                           is normal; this is fairer than low_star_rate when an attribute belongs mostly to one
--                           kind of product (e.g. scent and perfume)
-- Values     lower-cased and trimmed ("Liquid" = "liquid"); a missing value is its own group, "unknown"
-- Check      before small groups are dropped, n_products adds up to all tiered products for every attribute
--            (Beauty 38,322, Health 39,082)
-- Runtime    see queries/README.md
WITH p AS (                         -- one row per product with a tier
    SELECT category, tier, low_star_rate, price_band,
           coalesce(lower(trim(item_form)), 'unknown') AS item_form,
           coalesce(lower(trim(scent)), 'unknown')     AS scent
    FROM read_parquet('{root}/gold/product_stats/*.parquet')
    WHERE qualified
),
groups AS (                         -- one row per category x attribute x value
    SELECT category,
           CASE WHEN GROUPING(item_form) = 0 THEN 'item_form'
                WHEN GROUPING(scent) = 0     THEN 'scent'
                ELSE 'price_band' END              AS attribute,
           coalesce(item_form, scent, price_band) AS value,      -- the other two are NULL in each grouping set
           count(*)                               AS n_products,
           avg(low_star_rate)                     AS low_star_rate,
           avg((tier = 'bad')::int)               AS bad_share
    FROM p
    GROUP BY GROUPING SETS ((category, item_form), (category, scent), (category, price_band))
    HAVING count(*) >= 50
),
cat AS (
    SELECT category, avg(low_star_rate) AS cat_rate FROM p GROUP BY category
)
SELECT split_part(g.category, '_', 1)          AS category,
       g.attribute, g.value, g.n_products,
       round(g.low_star_rate, 3)               AS low_star_rate,
       round(g.low_star_rate - c.cat_rate, 3)  AS gap,
       round(g.bad_share, 2)                   AS bad_share
FROM groups g
JOIN cat c ON c.category = g.category
QUALIFY row_number() OVER (PARTITION BY g.category, g.attribute ORDER BY g.bad_share DESC) <= 5
     OR row_number() OVER (PARTITION BY g.category, g.attribute ORDER BY g.bad_share ASC)  <= 5
ORDER BY g.category, g.attribute, g.bad_share DESC;
