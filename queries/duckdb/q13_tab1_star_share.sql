-- q13  Dashboard overview, stars: per category and month, how many reviews have 1, 2, 3, 4 and 5 stars
-- Question   What does the mix of star ratings look like in each of the 10 categories? The page picks the month.
-- Data       silver/reviews from both data locations, all products (no minimum number of reviews). The gold
--            tables only keep low-star vs the rest, so this reads silver, but only 2 of its columns
--            (rating, year_month: under 1% of the bytes, Parquet reads columns separately)
-- Check      reviews summed over the 5 ratings = n_reviews in gold/category_month (diff_month must be 0)
-- Runtime    see queries/README.md
WITH s AS (                         -- one row = category x month x star rating
    SELECT category, year_month, rating::INT AS rating, count(*) AS n_reviews
    FROM read_parquet(['{root}/silver/reviews/*/*.parquet',
                       '{root}/other_categories/silver/reviews/*/*.parquet'], hive_partitioning = true)
    GROUP BY ALL
),
cm AS (
    SELECT category, year_month, n_reviews AS month_total
    FROM read_parquet(['{root}/gold/category_month/*.parquet',
                       '{root}/other_categories/gold/category_month/*.parquet'])
)
SELECT s.category, s.year_month, s.rating, s.n_reviews,
       round(s.n_reviews / sum(s.n_reviews) OVER (PARTITION BY s.category, s.year_month), 4) AS share,
       (sum(s.n_reviews) OVER (PARTITION BY s.category, s.year_month) - cm.month_total)::BIGINT AS diff_month
FROM s JOIN cm USING (category, year_month)
ORDER BY s.year_month DESC, s.category, s.rating;
