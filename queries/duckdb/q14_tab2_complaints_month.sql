-- q14  Dashboard complaints page: per category, month and tier, how many low-star reviews make each complaint
-- Question   What do low-star reviews complain about in the chosen month (or 6 months), and which complaints do
--            bad-tier products get more of than good-tier ones? The page picks the category, month and window and
--            adds the months up, so this returns every month.
-- Data       gold/review_tags: every low-star review of Beauty and Health with the model's complaint tags (the other
--            categories have no tags). Products with < 100 reviews have no tier: kept as 'untiered', so the
--            complaint shares cover all low-star reviews. gold/product_month gives all reviews per tier (any rating),
--            the base for "per 100 reviews". gold/tag_model_metrics gives the tagging model's test scores per tag.
-- Columns    n_tag      low-star reviews with this complaint
--            n_low      all low-star reviews (same for every tag of a category x month x tier)
--            n_reviews  all reviews of the tier, any rating (NULL for 'untiered')
--            precision, recall, f1  the model's scores for the tag on the test reviews (the page corrects a count
--                       with x precision / recall)
-- Technique  sum over every tag column at once (COLUMNS), UNPIVOT (one column per tag -> one row per tag; the other
--            category's tags are NULL and dropped), window sum for the check
-- Check      low-star reviews per category x month = n_low in gold/category_month (diff_low must be 0)
-- Runtime    see queries/README.md
WITH counts AS (                    -- one row = category x month x tier
    SELECT category, year_month, coalesce(tier, 'untiered') AS tier, count(*) AS n_low,
           sum(COLUMNS(* EXCLUDE (review_id, parent_asin, brand, tier, rating, year_month, category)))
    FROM read_parquet('{root}/gold/review_tags/*/*.parquet', hive_partitioning = true)
    GROUP BY ALL
),
long AS (                           -- one row = category x month x tier x tag
    UNPIVOT counts ON COLUMNS(* EXCLUDE (category, year_month, tier, n_low)) INTO NAME tag VALUE n_tag
),
totals AS (                         -- all reviews per category x month x tier
    SELECT category, year_month, tier, sum(n_reviews)::BIGINT AS n_reviews
    FROM read_parquet('{root}/gold/product_month/*.parquet')
    GROUP BY ALL
),
cm AS (
    SELECT category, year_month, n_low AS month_low
    FROM read_parquet('{root}/gold/category_month/*.parquet')
),
checked AS (                        -- low-star reviews per category x month, added up over the tiers
    SELECT category, year_month, sum(n_low) AS low_all_tiers
    FROM counts GROUP BY ALL
)
SELECT l.category, l.year_month, l.tier, l.tag, l.n_tag::BIGINT AS n_tag, l.n_low, t.n_reviews,
       round(mm.precision, 3) AS precision, round(mm.recall, 3) AS recall, round(mm.f1, 3) AS f1,
       (c.low_all_tiers - cm.month_low)::BIGINT AS diff_low
FROM long l
LEFT JOIN totals t  USING (category, year_month, tier)
JOIN checked c      USING (category, year_month)
LEFT JOIN cm        USING (category, year_month)
LEFT JOIN read_json('{root}/gold/tag_model_metrics/*.json') mm ON mm.category = l.category AND mm.tag = l.tag
ORDER BY l.year_month DESC, l.category, CASE l.tier WHEN 'good' THEN 1 WHEN 'mid' THEN 2 WHEN 'bad' THEN 3 ELSE 4 END,
         l.n_tag DESC;
