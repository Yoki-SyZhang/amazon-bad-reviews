-- q24  EDA: the data per category: reviews before and after cleaning, duplicates, low-star reviews, products,
--      missing product fields, and the dates covered
-- Question   How big is each category, what did cleaning remove, and how much of the product details is missing?
-- Data       gold/_run_summary (one row = category: counts from cleaning and missing shares, written by the Spark
--            jobs) and gold/category_month, from both data locations: the main categories (Beauty, Health) and
--            the 8 comparison categories
-- Techniques read_parquet over two folders with filename = true to tell them apart, join with a GROUP BY of
--            category_month, ratio columns
-- Check      reviews after cleaning = reviews summed over category_month (diff_reviews must be 0)
-- Runtime    see queries/README.md
WITH s AS (
    SELECT CASE WHEN filename LIKE '%other_categories%' THEN 'comparison' ELSE 'main' END AS dataset, * EXCLUDE filename
    FROM read_parquet(['{root}/gold/_run_summary/*.parquet',
                       '{root}/other_categories/gold/_run_summary/*.parquet'], filename = true, union_by_name = true)
),
m AS (
    SELECT category, sum(n_reviews) AS month_reviews, sum(n_low) AS n_low
    FROM read_parquet(['{root}/gold/category_month/*.parquet',
                       '{root}/other_categories/gold/category_month/*.parquet'])
    GROUP BY category
)
SELECT dataset, category, raw_reviews, duplicates_removed,
       round(duplicates_removed / raw_reviews, 4) AS duplicate_share,
       silver_reviews AS reviews, n_low, round(n_low / silver_reviews, 4) AS low_share,
       silver_products AS products,
       round(price_missing, 3) AS price_missing, round(item_form_missing, 3) AS item_form_missing,
       round(scent_missing, 3) AS scent_missing,
       strftime(first_review, '%Y-%m') AS first_month, strftime(last_review, '%Y-%m') AS last_month,
       silver_reviews - month_reviews AS diff_reviews
FROM s JOIN m USING (category)
ORDER BY dataset DESC, reviews DESC;
