# Queries

Every analysis query of the project, one file per query, numbered across both engines. Dashboard queries carry
the tab they feed in their name (`q10_tab1_...`). Notebooks and the dashboard run these files; the queries are not
copied anywhere else. Each file starts with what it answers, the techniques it uses and how its result is checked.

```bash
python queries/run_duckdb.py q02     # DuckDB on the Parquet files in GCS (read in place, nothing downloaded)
python queries/run_mongo.py q07      # MongoDB Atlas, as the read-only user
python queries/run_duckdb.py q18 --param category=Beauty_and_Personal_Care --param asin=B0C6B6KRJC   # one product
python queries/run_mongo.py q20 --param asin=B000BBF4KO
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
| q10 | `duckdb/q10_tab1_category_kpi.sql` | Dashboard overview: reviews per day and low-star rate per category and month, MoM / YoY | `read_parquet` over two folders, self-join on month − 1 / − 12, window sum | all-time total = silver rows (`diff_total` = 0) | 1.5 s |
| q11 | `duckdb/q11_tab1_tier_rate_recent.sql` | Dashboard overview: low-star rate per tier, 1 month and 6 months up to each month | GROUP BY ALL, RANGE window over dates, ORDER BY CASE | 6-month window = plain GROUP BY for 2023-03 | 3.8 s |
| q12 | `duckdb/q12_tab1_alerts_by_month.sql` | Dashboard overview and complaints page: products in alert per category and month (the backtest rule), and in the 6 months up to it | two RANGE windows over dates, named WINDOW, FILTER, range join + count(DISTINCT) for the 6-month count | 2023-03 = plain GROUP BY over the two date ranges; 6-month count between the month's count and the sum of 6 months | 13.4 s |
| q13 | `duckdb/q13_tab1_star_share.sql` | Dashboard overview: reviews with 1, 2, 3, 4 and 5 stars per category and month | `read_parquet` on silver reading 2 columns only, hive partitions, window sum for the share | 5 ratings add up to gold `category_month` (`diff_month` = 0) | 19 s |
| q14 | `duckdb/q14_tab2_complaints_month.sql` | Dashboard complaints page: low-star reviews with each complaint per category, month and tier | COLUMNS sum, UNPIVOT, joins with all reviews per tier and the model's test scores (`read_json`) | low-star reviews per month = gold `category_month` (`diff_low` = 0); all months added up = q02 | 3.8 s |
| q15 | `duckdb/q15_tab2_alert_products.sql` | Dashboard complaints page: the 10 products in alert with the largest rise in low-star reviews (rise × reviews) per category and month; per product and month their reviews, low-star reviews, 6-month rate and complaint counts, so the page adds up any window | two RANGE windows, QUALIFY row_number(), semi-join (IN), COLUMNS sum | ranked rows per month = min(10, q12 products in alert): 2,195 category-months, 0 differences; tagged reviews = low-star reviews in all 20,639 Beauty / Health product-months | 40.8 s |
| q16 | `duckdb/q16_tab2_subcategory_month.sql` | Dashboard complaints page: reviews and low-star reviews per subcategory group (the tier groups) and month | join on the product table, CASE to name the pooled group, window sum for the check | reviews over the groups = `product_month` per category × month (`diff` = 0) | 9.3 s |
| q17 | `duckdb/q17_tab2_brand_window.sql` | Dashboard complaints page: the 10 brands with the highest low-star rate per category, month and window (1 or 6 months), change vs the same window 6 months earlier, complaint counts in the window | range join of each month with the months before it, FILTER for two windows in one pass, QUALIFY row_number(), second range join + COLUMNS sum for complaints | tagged low-star reviews in the window = `product_month` (`diff_low` = 0 in all 5,589 Beauty / Health rows with low-star reviews); SUPRUS 1 month checked by hand (2022-09 0.300 → 2023-03 0.558) | 27.7 s |
| q18 | `duckdb/q18_tab3_product_month.sql` | Dashboard product page: one product (inputs `category`, `asin`), every month from its first review: reviews, low-star rate, 6-month rate, alert, complaint counts | `generate_series` for months without reviews, two ROWS windows, COLUMNS sum, query inputs | 6-month rate and reviews = q15 in all 16 months of B0C6B6KRJC; months add up to `product_stats` (3,158 / 304); tagged reviews = low-star reviews (`diff_low` = 0) | 6.7 s |
| q19 | `duckdb/q19_tab3_subcategory_complaints.sql` | Dashboard product page: low-star reviews with each complaint per subcategory group and month, to compare a product with its subcategory | join with the product table, CASE for the pooled group, COLUMNS sum | low-star reviews = q16 in all 5,382 Beauty / Health subcategory-months (`diff_low` = 0) | 10.6 s |
| q20 | `mongo/q20_tab3_product_reviews.js` | Dashboard product page: one product's (input `asin`) most helpful low-star reviews, overall and the top 5 for each complaint | `$match` on the `{parent_asin, rating}` index, `$facet`, `$unwind` + `$group` with `$topN`, `$substrCP` | each review has its complaint in `tags`; top 5 = a plain `find` sorted by helpful votes | 0.1 s |
| q21 | `duckdb/q21_tab3_product_list.sql` | Dashboard product page: products with ≥ 100 reviews with subcategory group, brand, tier, and whether their reviews are in Atlas (the page lists those and the products in alert) | `read_parquet` over two folders with `union_by_name`, `read_ndjson` of one field, LEFT JOIN as a flag | products per category = `product_month` (0 differences, 378,946 products); all 10,200 sampled products found | 44.9 s |

Times are from a laptop: DuckDB reading GCS over the network, Atlas on the free M0 tier.

The Spark jobs in `spark/` do the full-data aggregations (49M reviews); they are whole jobs, not single queries.
