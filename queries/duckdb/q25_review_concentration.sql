-- q25  EDA: how reviews are spread over products and months, and how much the low-star rate differs between
--      subcategories
-- Question   Do a few products hold most of the reviews, does a product get enough reviews in one month to be
--            ranked again each month, and is one low-star rate fair for a whole category? These shape the tiers:
--            only products with >= 100 reviews are ranked, over all their reviews, and only within a subcategory.
-- Data       gold/product_stats (one row = product: reviews, low-star reviews, subcategory) and gold/product_month
--            (one row = tiered product x month with a review), Beauty and Health. tier_groups = subcategory groups
--            the tiers are cut in (subcategories with < 30 tiered products are pooled into one group)
-- Techniques FILTER aggregates, a subquery per subcategory with HAVING, quantiles over subcategories with
--            >= 10,000 reviews
-- Check      reviews summed over products = reviews in gold/category_month (diff_reviews must be 0)
-- Runtime    see queries/README.md
WITH p AS (
    SELECT category, subcat, n_reviews, n_low, tier_group, tier
    FROM read_parquet('{root}/gold/product_stats/*.parquet')
),
spread AS (                         -- one row = category: low-star rate across its larger subcategories
    SELECT category, count(*) AS subcats, min(rate) AS subcat_rate_min, quantile_cont(rate, 0.5) AS subcat_rate_median,
           max(rate) AS subcat_rate_max
    FROM (SELECT category, subcat, sum(n_low) / sum(n_reviews) AS rate
          FROM p WHERE subcat IS NOT NULL GROUP BY ALL HAVING sum(n_reviews) >= 10000)
    GROUP BY category
),
pm AS (                             -- one row = category: reviews a tiered product gets in a month
    SELECT category, median(n_reviews) AS median_reviews_per_month,
           avg((n_reviews >= 30)::INT) AS share_months_30plus
    FROM read_parquet('{root}/gold/product_month/*.parquet')
    GROUP BY category
),
cm AS (
    SELECT category, sum(n_reviews) AS month_reviews
    FROM read_parquet('{root}/gold/category_month/*.parquet') GROUP BY category
)
SELECT category,
       count(*)                                                        AS products,
       median(n_reviews)                                               AS median_reviews_per_product,
       count(*) FILTER (WHERE n_reviews >= 100)                        AS products_100plus,
       round(products_100plus / products, 4)                           AS share_products_100plus,
       round(sum(n_reviews) FILTER (WHERE n_reviews >= 100) / sum(n_reviews), 4) AS share_reviews_100plus,
       count(DISTINCT tier_group) FILTER (WHERE tier IS NOT NULL)      AS tier_groups,
       any_value(median_reviews_per_month)                             AS median_reviews_per_month,
       round(any_value(share_months_30plus), 4)                        AS share_months_30plus,
       any_value(subcats)                                              AS subcats,
       round(any_value(subcat_rate_min), 4)                            AS subcat_rate_min,
       round(any_value(subcat_rate_median), 4)                         AS subcat_rate_median,
       round(any_value(subcat_rate_max), 4)                            AS subcat_rate_max,
       sum(n_reviews) - any_value(month_reviews)                       AS diff_reviews
FROM p JOIN spread USING (category) JOIN pm USING (category) JOIN cm USING (category)
GROUP BY category
ORDER BY category;
