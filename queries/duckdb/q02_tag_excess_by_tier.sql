-- q02  Q1: which complaints do bad-tier products get MORE of than good-tier products?
-- Question   Q1 (main line). Bad-tier products get ~27% low-star reviews, good-tier ~7% (q01). Which complaint
--            types make up the difference?
-- Technique  sum over every tag column at once (COLUMNS), UNPIVOT (one column per tag -> one row per tag),
--            FILTER to put the tiers side by side, joins with product_month (all reviews per tier) and with the
--            model's test scores (gold/tag_model_metrics)
-- Columns    share_*     share of the tier's LOW-STAR reviews that make this complaint
--            per100_*    low-star reviews with this complaint per 100 reviews of any rating (= share x low-star rate),
--                        so tiers are compared on the same scale
--            excess      per100_bad - per100_good: how many more of these complaints per 100 reviews in the bad tier
--            times       per100_bad / per100_good
--            excess_adj  excess x precision / recall: corrects a tag the model over- or under-reports
--                        (assumes the model is as accurate in every tier)
-- Check      low-star reviews per tier here = q01's n_low (every low-star review of a tiered product got tags)
-- Runtime    see queries/README.md
WITH counts AS (                    -- one row per category x tier: low-star reviews, and how many carry each tag
    SELECT category, tier, count(*) AS n_low,
           sum(COLUMNS(* EXCLUDE (review_id, category, parent_asin, brand, tier, rating, year_month)))
    FROM read_parquet('{root}/gold/review_tags/*/*.parquet', hive_partitioning = true)
    WHERE tier IS NOT NULL          -- products with < 100 reviews have no tier
    GROUP BY category, tier
),
long AS (                           -- one row per category x tier x tag; the other category's tags are NULL: dropped
    UNPIVOT counts ON COLUMNS(* EXCLUDE (category, tier, n_low)) INTO NAME tag VALUE n_tag
),
totals AS (                         -- all reviews (any rating) per category x tier
    SELECT category, tier, sum(n_reviews) AS n_reviews
    FROM read_parquet('{root}/gold/product_month/*.parquet')
    GROUP BY category, tier
),
wide AS (                           -- one row per category x tag, tiers side by side
    SELECT l.category, l.tag,
           max(n_tag / n_low)               FILTER (WHERE l.tier = 'good') AS share_good,
           max(n_tag / n_low)               FILTER (WHERE l.tier = 'mid')  AS share_mid,
           max(n_tag / n_low)               FILTER (WHERE l.tier = 'bad')  AS share_bad,
           max(100 * n_tag / t.n_reviews)   FILTER (WHERE l.tier = 'good') AS per100_good,
           max(100 * n_tag / t.n_reviews)   FILTER (WHERE l.tier = 'bad')  AS per100_bad
    FROM long l
    JOIN totals t ON t.category = l.category AND t.tier = l.tier
    GROUP BY l.category, l.tag
),
model AS (                          -- test-set scores from spark/distill_tags.py
    SELECT category, tag, precision, recall, f1
    FROM read_json('{root}/gold/tag_model_metrics/*.json')
)
SELECT split_part(w.category, '_', 1)                            AS category,
       w.tag,
       round(share_good, 3) AS share_good, round(share_mid, 3) AS share_mid, round(share_bad, 3) AS share_bad,
       round(per100_good, 2) AS per100_good, round(per100_bad, 2) AS per100_bad,
       round(per100_bad - per100_good, 2)                        AS excess,
       round(per100_bad / per100_good, 1)                        AS times,
       round(m.f1, 2)                                            AS f1,
       round((per100_bad - per100_good) * m.precision / m.recall, 2) AS excess_adj
FROM wide w
JOIN model m ON m.category = w.category AND m.tag = w.tag
ORDER BY w.category, excess DESC;
