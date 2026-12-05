# Queries

Every analysis query of the project, one file per query, numbered across both engines. Notebooks and the dashboard
run these files; the queries are not copied anywhere else. Each file starts with what it answers, the techniques it
uses and how its result is checked.

```bash
python queries/run_duckdb.py q02     # DuckDB on the Parquet files in GCS (read in place, nothing downloaded)
python queries/run_mongo.py q07      # MongoDB Atlas, as the read-only user
```

DuckDB reads `gs://` with your own Google login: run `gcloud auth application-default login` once. `GCS_BUCKET`,
`MONGODB_URI_READONLY` and `MONGODB_DB` come from `.env`.

| # | File | Answers | Techniques | Check | Time |
|---|---|---|---|---|---|
| q01 | `duckdb/q01_tier_low_star_rate.sql` | Low-star rate per product tier (ask it twice 1/2) | aggregation, join with Spark's result | DuckDB − Spark = 0 in every row | 2.0 s |
| q02 | `duckdb/q02_tag_excess_by_tier.sql` | Q1: complaints the bad tier has more of | `COLUMNS(*)` sums, UNPIVOT, FILTER, two joins | low-star reviews per tier = q01 | 3.3 s |
| q03 | `duckdb/q03_attribute_low_star_rate.sql` | Q2: item form, scent, price band | GROUPING SETS, GROUPING(), QUALIFY with two window ranks | groups add up to all tiered products | 1.9 s |
| q04 | `duckdb/q04_product_vs_subcategory.sql` | Q1 per product: far worse than its subcategory, and why | window avg / count / percent_rank, QUALIFY, semi-join, UNPIVOT + arg_max | window average = GROUP BY average | 10.8 s |
| q05 | `duckdb/q05_worst_brand_per_subcategory.sql` | Q2 for brand: worst brand per subcategory, and why | GROUP BY + HAVING, window count, QUALIFY, join with 8M reviews | low-star count = tagged reviews found | 5.0 s |
| q06 | `duckdb/q06_early_warning_backtest.sql` | Q3: does a rising low-star rate warn early? | RANGE windows over months, LAG, CROSS JOIN VALUES, FILTER | windows recomputed on 200 random rows | 4.0 s |
| q07 | `mongo/q07_keyword_share_by_tier.js` | Q1, keyword version (Atlas Search) | `$search` compound, `$unionWith`, `$group`, `$lookup` sub-pipeline | denominators = plain counts | 4.5 s |
| q08 | `mongo/q08_tag_share_by_tier.js` | DeepSeek tag share per tier, from Atlas (ask it twice 2/2, side A) | `$group` + `$push`, double `$unwind`, `$cond` pivot | equals q09 | 0.5 s |
| q09 | `duckdb/q09_tag_share_by_tier.sql` | The same from the raw label files (side B) | `read_json`, struct expansion, UNPIVOT, UNION ALL, FILTER | equals q08: 28 rows, 0 differences | 2.1 s |

Times are from a laptop: DuckDB reading GCS over the network, Atlas on the free M0 tier.

The Spark jobs in `spark/` do the full-data aggregations (49M reviews); they are whole jobs, not single queries.
