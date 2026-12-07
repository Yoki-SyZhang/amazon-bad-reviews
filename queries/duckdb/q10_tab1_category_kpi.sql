-- q10  Dashboard overview, KPI table: per category and month, reviews per day and low-star rate, with change vs
--      the month before (MoM) and the same month a year before (YoY)
-- Question   How big is each category and how bad, and is it getting better or worse? 10 categories: Beauty and
--            Health (main data) + 8 comparison categories (stored under other_categories/).
-- Days       Reviews per day, so a month that is only partly covered can be compared with full months: the data
--            ends 2023-09-12 to 09-14, so 2023-09 counts only the days up to the category's last review.
-- Units      reviews_per_day change in %; low-star rate change in percentage points (pp)
-- Technique  read_parquet over a list of two folders, self-join on month - 1 and month - 12 (a month with no
--            reviews is missing, so "the row before" is not always last month), window sum for the all-time total
-- Check      diff_total = all-time reviews - rows in silver (gold/_run_summary) must be 0 in every category
-- Runtime    see queries/README.md
WITH cm AS (                        -- one row = category x month, all products
    SELECT category, strptime(year_month || '-01', '%Y-%m-%d')::DATE AS month, n_reviews, n_low
    FROM read_parquet(['{root}/gold/category_month/*.parquet',
                       '{root}/other_categories/gold/category_month/*.parquet'])
),
rs AS (                             -- one row = category: first and last review, rows in silver
    SELECT category, first_review::DATE AS first_day, last_review::DATE AS last_day, silver_reviews
    FROM read_parquet(['{root}/gold/_run_summary/*.parquet',
                       '{root}/other_categories/gold/_run_summary/*.parquet'])
),
m AS (                              -- days with data in each month, reviews per day, low-star rate
    SELECT cm.*, rs.silver_reviews,
           least(last_day(month), rs.last_day) - greatest(month, rs.first_day) + 1 AS days,
           rs.last_day < last_day(month)                                          AS month_to_date,
           n_reviews / days                                                       AS per_day,
           n_low / n_reviews                                                      AS rate
    FROM cm JOIN rs USING (category)
)
SELECT m.category, strftime(m.month, '%Y-%m') AS year_month, m.days, m.month_to_date,
       m.n_reviews, m.n_low,
       round(m.per_day, 1)                             AS reviews_per_day,
       round((m.per_day / prev.per_day - 1) * 100, 1)   AS reviews_per_day_mom_pct,
       round((m.per_day / ago.per_day - 1) * 100, 1)    AS reviews_per_day_yoy_pct,
       round(m.rate, 4)                                 AS low_star_rate,
       round((m.rate - prev.rate) * 100, 2)             AS low_star_rate_mom_pp,
       round((m.rate - ago.rate) * 100, 2)              AS low_star_rate_yoy_pp,
       sum(m.n_reviews) OVER (PARTITION BY m.category)::BIGINT AS total_reviews,   -- a sum is int128; pandas needs int64
       total_reviews - m.silver_reviews                 AS diff_total
FROM m
LEFT JOIN m AS prev ON prev.category = m.category AND prev.month = m.month - INTERVAL 1 MONTH
LEFT JOIN m AS ago  ON ago.category  = m.category AND ago.month  = m.month - INTERVAL 12 MONTH
ORDER BY m.month DESC, m.n_reviews DESC;
