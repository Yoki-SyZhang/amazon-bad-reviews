-- q16  Dashboard complaints page, subcategories: reviews and low-star reviews per subcategory and month
-- Question   Inside the chosen category, which subcategories are getting worse? The page picks the category and
--            month and draws the 6 months up to it: 1 month = each month's rate, 6 months = the rate over the 6
--            months ending at each point (sums of reviews first, so busy months count more).
-- Data       gold/product_month from both data locations (products with >= 100 reviews; the subcategory comes
--            from the product descriptions, which only these products are joined to), gold/product_stats for the
--            subcategory group used for the tiers: subcategories with < 30 such products (mostly promotion pages
--            such as "Subscribe & Save" or "Customers' Most-Loved") are pooled into one group, so each category has
--            6-24 groups and the lines match the subcategories the tiers were ranked in.
-- Columns    n_products  products with a review that month
-- Check      reviews summed over the subcategories = reviews in product_month per category x month (diff must be 0)
-- Runtime    see queries/README.md
WITH pm AS (
    SELECT category, parent_asin, year_month, n_reviews, n_low
    FROM read_parquet(['{root}/gold/product_month/*.parquet',
                       '{root}/other_categories/gold/product_month/*.parquet'])
),
ps AS (
    SELECT category, parent_asin,
           CASE tier_group WHEN '_pooled_small_subcats' THEN 'Other (small subcategories)' ELSE tier_group END AS subcat
    FROM read_parquet(['{root}/gold/product_stats/*.parquet',
                       '{root}/other_categories/gold/product_stats/*.parquet'])
),
s AS (                              -- one row = category x subcategory x month
    SELECT pm.category, coalesce(ps.subcat, '(none)') AS subcat, pm.year_month,   -- '(none)': a product with no group
           count(*) AS n_products, sum(pm.n_reviews)::BIGINT AS n_reviews, sum(pm.n_low)::BIGINT AS n_low
    FROM pm LEFT JOIN ps ON ps.category = pm.category AND ps.parent_asin = pm.parent_asin
    GROUP BY ALL
),
c AS (                              -- the same totals without the join, for the check
    SELECT category, year_month, sum(n_reviews) AS month_reviews FROM pm GROUP BY ALL
)
SELECT s.*, round(s.n_low / s.n_reviews, 4) AS low_star_rate,
       (sum(s.n_reviews) OVER (PARTITION BY s.category, s.year_month) - c.month_reviews)::BIGINT AS diff
FROM s JOIN c USING (category, year_month)
ORDER BY s.year_month DESC, s.category, s.n_reviews DESC;
