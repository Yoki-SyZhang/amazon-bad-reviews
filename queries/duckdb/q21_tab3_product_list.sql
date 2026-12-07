-- q21  Dashboard product page: the products a reader can pick, with the facts shown next to the name
-- Question   Which products can the product page show, and what kind of product is each (subcategory, brand, tier,
--            store, price, attributes, dates of the first and last review)?
-- Data       gold/product_stats of Beauty and Health (the page offers only these two): products with >= 100
--            reviews, the ones with a tier and a month-by-month history (q18); gold/review_sample/products: the 10,200 products whose reviews are in Atlas
-- Columns    subcat   the subcategory group of the other pages (subcategories with < 30 such products pooled)
--            tier     good / mid / bad: the product's low-star rate over all its reviews against the other products
--                     of its subcategory group (lowest third = good, highest third = bad)
--            in_sample  the product's review texts are in Atlas (the page lists these and the products in alert)
--            item_form, scent, material, skin_type  as the seller filled them in (NULL = not filled in)
-- Technique  read_ndjson of one field, LEFT JOIN as a flag
-- Check      products per category = products in gold/product_month (q16's products); all 10,200 sampled products found
-- Runtime    see queries/README.md
WITH sample AS (
    SELECT DISTINCT _id AS parent_asin
    FROM read_ndjson('{root}/gold/review_sample/products/part-*', columns = {'_id': 'VARCHAR'})
)
SELECT category, p.parent_asin, title, brand,
       CASE tier_group WHEN '_pooled_small_subcats' THEN 'Other (small subcategories)' ELSE tier_group END AS subcat,
       tier, n_reviews, n_low, round(low_star_rate, 4) AS low_star_rate, round(avg_rating, 2) AS avg_rating,
       price, price_band, s.parent_asin IS NOT NULL AS in_sample,
       store, item_form, scent, material, skin_type,
       strftime(first_review, '%Y-%m') AS first_review, strftime(last_review, '%Y-%m') AS last_review
FROM read_parquet('{root}/gold/product_stats/*.parquet') p
LEFT JOIN sample s ON s.parent_asin = p.parent_asin
WHERE tier_group IS NOT NULL
ORDER BY category, n_reviews DESC;
