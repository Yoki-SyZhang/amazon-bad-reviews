# Key numbers: comparison categories

Eight more Amazon categories, used only by the dashboard overview to show how Beauty and Health compare. They go
through the same `build_silver.py` and `build_gold.py` as the main data, with the same definitions, and are stored
under `other_categories/` in the bucket so the main data's tables and queries are not touched. They have no
complaint tags.

## Download (`ingest/hf_to_gcs.sh`)

**Answers:** how much data was added and how long it took.

**Query:** reviews + meta files streamed from Hugging Face into GCS on the Dataproc master; size checked per file.

| | Files | Bytes |
|---|---|---|
| Reviews | 8 | 93,647,419,598 |
| Meta | 8 | 29,595,956,301 |
| Total | 16 | 123,243,375,899 |

All 16 sizes match Hugging Face. 14 files in parallel at 17–38 MB/s each; the largest (Home_and_Kitchen reviews,
31.4 GB) took 809 s. Raw files were deleted after the gold checks passed.

## Cleaning (`spark/build_silver.py`)

**Answers:** how many reviews and products each category has after cleaning.

**Query:** drop rows without rating or product, drop duplicates (same user, item, time). 3,991 s on 8 vCPUs.

| Category | Raw reviews | Duplicates removed | Reviews | Products |
|---|---|---|---|---|
| Home_and_Kitchen | 67,409,944 | 672,096 | 66,737,848 | 3,735,584 |
| Electronics | 43,886,944 | 478,018 | 43,408,926 | 1,610,012 |
| Sports_and_Outdoors | 19,595,170 | 215,123 | 19,380,047 | 1,587,421 |
| Pet_Supplies | 16,827,862 | 154,838 | 16,673,024 | 492,798 |
| Toys_and_Games | 16,260,406 | 174,053 | 16,086,353 | 890,874 |
| Grocery_and_Gourmet_Food | 14,318,520 | 130,961 | 14,187,559 | 603,274 |
| Office_Products | 12,845,712 | 130,617 | 12,715,095 | 710,503 |
| Baby_Products | 6,028,884 | 60,926 | 5,967,958 | 217,724 |
| **Total** | 197,173,442 | 2,016,632 | **195,156,810** | 9,848,190 |

No row lacked a rating or product; `review_id` is unique in every category; every review matches a product.

## Gold tables (`spark/build_gold.py`)

**Answers:** low-star rate per category and per tier, on the same definitions as Beauty and Health.

**Query:** products with ≥ 100 reviews get a tier (thirds by low-star rate within their subcategory). 2,703 s.

| Category | Low-star rate | Tiered products | Their share of reviews | Good | Mid | Bad |
|---|---|---|---|---|---|---|
| Beauty (main data) | 17.2% | 38,322 | 66% | 7.9% | 15.4% | 28.4% |
| Health (main data) | 15.4% | 39,082 | 73% | 6.6% | 13.7% | 26.3% |
| Grocery_and_Gourmet_Food | 17.8% | 23,885 | 61% | 7.8% | 15.4% | 29.4% |
| Pet_Supplies | 17.8% | 24,205 | 75% | 7.2% | 15.4% | 30.5% |
| Electronics | 17.3% | 64,946 | 70% | 7.7% | 15.8% | 29.7% |
| Home_and_Kitchen | 15.7% | 99,484 | 62% | 5.7% | 13.2% | 27.0% |
| Office_Products | 15.1% | 21,233 | 59% | 5.6% | 13.1% | 27.4% |
| Toys_and_Games | 14.7% | 28,783 | 54% | 4.8% | 11.6% | 28.2% |
| Baby_Products | 14.5% | 9,397 | 70% | 5.5% | 12.5% | 25.7% |
| Sports_and_Outdoors | 14.1% | 29,609 | 53% | 5.2% | 11.7% | 25.0% |

Checks (`gold/_checks`), all equal: product review counts = silver rows = `category_month` total (195,156,810);
`product_month` = reviews of tiered products (123,790,024); every tiered product has a tier (301,542).

`category_month` (category × month, all products) was also added for Beauty and Health by rerunning
`build_gold.py` on the main data; a row hash of `product_stats`, `product_month`, `tier_cuts` and
`_ask_twice_spark` was the same before and after, and q01 still shows 0 difference.

## Latest months

**Answers:** which months are complete.

**Query:** `category_month` and the last review date per category (`gold/_run_summary`).

Data ends 2023-09-12 to 09-14, so 2023-09 is month to date (12–14 days). From 2023-04 on, reviews per day fall in
all 10 categories at once (median change vs the same month a year before: 2023-03 +23%, 2023-04 −26%, 2023-08 −87%),
most likely because recent reviews were still coming in when the data was collected. The dashboard therefore treats
2023-03 as the latest reliable month; numbers per month are in `docs/numbers.md` (q10).
