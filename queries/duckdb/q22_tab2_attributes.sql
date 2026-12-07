-- q22  Dashboard complaints page, product attributes: for each value of an attribute, how bad are its products?
-- Question   Q2 on the dashboard. Inside the chosen category (and subcategory), which item forms, scents, materials,
--            skin types and price bands go with more bad-tier products and more low-star reviews, in a window
--            (1 month, or the 6 months up to the month) like the rest of the page?
-- Data       gold/product_stats (attributes, tier, subcategory group) and gold/product_month (reviews per month) of
--            Beauty and Health, products with a tier (>= 100 reviews). The window picks which products count (those
--            with a review in it) and which reviews are added up; a product's tier stays the one from all its
--            reviews, because one month has a median of 4 reviews per product, too few to rank products again.
-- Technique  range join of each month with the months before it (two windows in one pass), UNPIVOT (five attribute
--            columns -> one row per product x attribute; missing is written as '(missing)' first, because UNPIVOT
--            drops NULLs), GROUPING SETS + GROUPING() (whole category and each subcategory), window sum with FILTER
--            for the share of products that have a value, QUALIFY to drop small groups
-- Columns    year_month, months   the window: the month, and 1 or 6 months up to it (months from 2018-01)
--            n_products     products with this value and a review in the window
--            n_reviews      their reviews in the window; n_low = their 1-2 star reviews in the window
--            low_share      n_low / n_reviews: counts reviews, so busy products count more
--            bad_share      share of these products in the bad tier: counts products, each once. 1/3 is normal,
--                           since tiers are cut in thirds within each subcategory
--            filled         share of the products in the window (category or subcategory) with any value for the
--                           attribute; the page offers an attribute only where filled >= 10%
-- Values     lower-cased and trimmed ("Liquid" = "liquid"); price band without its sort letter ("a <$10" -> "<$10");
--            values with < 30 products in the window are dropped; missing values count in `filled` but are not listed
-- Check      reviews per category x month x window summed over the values of price band (with missing) = reviews of
--            the category's tiered products in product_month over the same months
-- Runtime    see queries/README.md
WITH p AS (                         -- one row per product with a tier; empty, NULL and 'unknown' = '(missing)'
    SELECT category, parent_asin, tier,
           CASE tier_group WHEN '_pooled_small_subcats' THEN 'Other (small subcategories)' ELSE tier_group END AS subcat,
           coalesce(nullif(lower(trim(item_form)), ''), '(missing)') AS item_form,
           coalesce(nullif(lower(trim(scent)), ''), '(missing)')     AS scent,
           coalesce(nullif(lower(trim(material)), ''), '(missing)')  AS material,
           coalesce(nullif(lower(trim(skin_type)), ''), '(missing)') AS skin_type,
           coalesce(nullif(regexp_replace(price_band, '^[a-z] ', ''), 'unknown'), '(missing)') AS price_band
    FROM read_parquet('{root}/gold/product_stats/*.parquet')
    WHERE tier IS NOT NULL
),
pm AS (                             -- reviews per product and month, from 5 months before the first month offered
    SELECT category, parent_asin, year_month, n_reviews, n_low
    FROM read_parquet('{root}/gold/product_month/*.parquet')
    WHERE year_month >= '2017-08'
),
w AS (                              -- the months offered x the two windows; `start` = first month of the window
    SELECT m.year_month, k.months,
           strftime(strptime(m.year_month || '-01', '%Y-%m-%d') - to_months(k.months - 1), '%Y-%m') AS start
    FROM (SELECT DISTINCT year_month FROM pm WHERE year_month >= '2018-01') m
    CROSS JOIN (VALUES (1), (6)) k(months)
),
pw AS (                             -- one row per product x month x window with a review in it
    SELECT pm.category, pm.parent_asin, w.year_month, w.months,
           sum(pm.n_reviews) AS n_reviews, sum(pm.n_low) AS n_low
    FROM w JOIN pm ON pm.year_month BETWEEN w.start AND w.year_month
    GROUP BY ALL
),
long AS (                           -- one row per product x attribute
    UNPIVOT p
    ON item_form, scent, material, skin_type, price_band
    INTO NAME attribute VALUE value
),
g AS (                              -- one row per category x (subcategory or all) x attribute x value x window
    SELECT l.category,
           CASE WHEN GROUPING(l.subcat) = 1 THEN 'All subcategories' ELSE l.subcat END AS subcat,
           l.attribute, l.value, pw.year_month, pw.months,
           count(*)                    AS n_products,
           sum(pw.n_reviews)::BIGINT   AS n_reviews,
           sum(pw.n_low)::BIGINT       AS n_low,
           avg((l.tier = 'bad')::int)  AS bad_share
    FROM pw JOIN long l ON l.category = pw.category AND l.parent_asin = pw.parent_asin
    GROUP BY GROUPING SETS ((l.category, l.attribute, l.value, pw.year_month, pw.months),
                            (l.category, l.subcat, l.attribute, l.value, pw.year_month, pw.months))
)
SELECT category, subcat, attribute, value, year_month, months, n_products, n_reviews, n_low,
       round(n_low / n_reviews, 4)  AS low_share,
       round(bad_share, 4)          AS bad_share,
       round(sum(n_products) FILTER (WHERE value <> '(missing)') OVER s
             / sum(n_products) OVER s, 4) AS filled
FROM g
WINDOW s AS (PARTITION BY category, subcat, attribute, year_month, months)
QUALIFY value <> '(missing)' AND n_products >= 30
ORDER BY category, subcat, attribute, year_month, months, bad_share DESC, n_products DESC
