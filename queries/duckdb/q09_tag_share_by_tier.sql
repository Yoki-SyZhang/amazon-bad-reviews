-- q09  Ask it twice (2 of 2), side B: share of low-star reviews with each complaint tag, per tier, from the label files
-- Question   The same numbers as q08 (Atlas review_labels), computed a second way: DuckDB reads DeepSeek's raw label
--            files in GCS, not the documents that mongo/load_labels.py built from them.
-- Technique  read_json on JSON lines, a struct expanded into columns (tags.*), UNPIVOT (NULL = tag not found, dropped),
--            UNION ALL of the two categories (each has its own tag list), window sum for the tier's review count,
--            conditional aggregation (FILTER) to put the tiers side by side
-- Data       tags is {tag: quote from the review}; a null or empty quote means the tag was not found
-- Check      every row equals q08 (shares to 4 decimals)
-- Runtime    see queries/README.md
WITH beauty AS (
    SELECT review_id, category, tier, split, tags.*
    FROM read_json('{root}/raw/deepseek_labels/labels_beauty.jsonl')
),
health AS (
    SELECT review_id, category, tier, split, tags.*
    FROM read_json('{root}/raw/deepseek_labels/labels_health.jsonl')
),
found AS (                          -- one row per review x tag it was given
    SELECT review_id, category, tier, split, tag
    FROM (UNPIVOT beauty ON COLUMNS(* EXCLUDE (review_id, category, tier, split)) INTO NAME tag VALUE quote)
    WHERE quote <> ''
    UNION ALL
    SELECT review_id, category, tier, split, tag
    FROM (UNPIVOT health ON COLUMNS(* EXCLUDE (review_id, category, tier, split)) INTO NAME tag VALUE quote)
    WHERE quote <> ''
),
reviews AS (                        -- reviews per category x tier in the label part
    SELECT category, tier, count(*) AS n_reviews
    FROM (SELECT category, tier, split FROM beauty UNION ALL SELECT category, tier, split FROM health)
    WHERE split = 'label'
    GROUP BY category, tier
),
shares AS (
    SELECT f.category, f.tier, f.tag, count(*) / any_value(r.n_reviews) AS share
    FROM found f
    JOIN reviews r ON r.category = f.category AND r.tier = f.tier
    WHERE f.split = 'label'
    GROUP BY f.category, f.tier, f.tag
)
SELECT split_part(category, '_', 1)                                   AS category,
       tag,
       round(coalesce(max(share) FILTER (WHERE tier = 'good'), 0), 4) AS good,
       round(coalesce(max(share) FILTER (WHERE tier = 'mid'), 0), 4)  AS mid,
       round(coalesce(max(share) FILTER (WHERE tier = 'bad'), 0), 4)  AS bad,
       round(coalesce(max(share) FILTER (WHERE tier = 'bad'), 0)
             - coalesce(max(share) FILTER (WHERE tier = 'good'), 0), 4) AS bad_minus_good
FROM shares
GROUP BY category, tag
ORDER BY category, bad_minus_good DESC;
