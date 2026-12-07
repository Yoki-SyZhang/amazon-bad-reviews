# Key numbers

Results worth quoting in the README and slides, one section per pipeline step. Each number says which script or
output it comes from.

## Distillation: how well the Spark model copies DeepSeek's tags

Script: `spark/distill_tags.py`. Settings (penalty C, yes/no threshold per tag) were chosen by 5-fold
cross-validation in `labeling/compare_classifiers.py`.

### Choosing the method (local, scikit-learn)

Same 600 test reviews for every method: the first 100 label reviews per category × tier by `md5(review_id + "32030")`.
"Extra" = 2,500 more DeepSeek-labeled reviews per category (`labeling/build_label_extra.py`), used for training only.

| Mean F1 over tags | words | words + pairs | sentences (MiniLM) |
|---|---|---|---|
| Beauty, original labels | 0.56 | 0.57 | 0.60 |
| Beauty, + extra | 0.60 | 0.62 | 0.58 |
| Health, original labels | 0.58 | 0.60 | 0.62 |
| Health, + extra | **0.69** | 0.64 | 0.64 |

Chosen: words TF-IDF + extra labels. It is the best or close to the best in both categories, and the cheapest to
run in Spark. The first Spark attempt (hashed words + pairs, ~520k features) overfit: recall 0.05–0.3.

### Test set on Spark (`gold/tag_model_metrics`)

300 test reviews per category. DeepSeek's tag is the truth. TP = both say yes, FP = model yes / DeepSeek no,
FN = model no / DeepSeek yes, TN = both say no. `F1 local` is the same setup in scikit-learn; a close match means
the settings carried over to Spark correctly.

**Beauty_and_Personal_Care**: mean F1 0.596 (local 0.595)

| Tag | True | TP | FP | FN | TN | Precision | Recall | F1 | F1 local |
|---|---|---|---|---|---|---|---|---|---|
| bad_smell | 41 | 36 | 10 | 5 | 249 | 0.78 | 0.88 | **0.83** | 0.84 |
| not_effective | 125 | 108 | 47 | 17 | 128 | 0.70 | 0.86 | **0.77** | 0.76 |
| shipping_problem | 27 | 21 | 8 | 6 | 265 | 0.72 | 0.78 | **0.75** | 0.74 |
| cheap_material | 23 | 16 | 12 | 7 | 265 | 0.57 | 0.70 | 0.63 | 0.60 |
| poor_durability | 28 | 16 | 7 | 12 | 265 | 0.70 | 0.57 | 0.63 | 0.67 |
| listing_mismatch | 45 | 27 | 15 | 18 | 240 | 0.64 | 0.60 | 0.62 | 0.64 |
| skin_hair_damage | 29 | 19 | 18 | 10 | 253 | 0.51 | 0.66 | 0.58 | 0.56 |
| hard_to_use | 34 | 21 | 23 | 13 | 243 | 0.48 | 0.62 | 0.54 | 0.54 |
| bad_texture | 41 | 23 | 22 | 18 | 237 | 0.51 | 0.56 | 0.53 | 0.52 |
| return_problem | 13 | 8 | 10 | 5 | 277 | 0.44 | 0.62 | 0.52 | 0.50 |
| poor_value_price | 15 | 8 | 11 | 7 | 274 | 0.42 | 0.53 | 0.47 | 0.49 |
| container_leak | 9 | 2 | 3 | 7 | 288 | 0.40 | 0.22 | 0.29 | 0.29 |

**Health_and_Household**: mean F1 0.672 (local 0.690; the gap comes from Spark's slightly different IDF formula,
and a local run with Spark's formula gives exactly 0.672)

| Tag | True | TP | FP | FN | TN | Precision | Recall | F1 | F1 local |
|---|---|---|---|---|---|---|---|---|---|
| inaccurate_reading | 2 | 2 | 0 | 0 | 298 | 1.00 | 1.00 | 1.00* | 1.00 |
| bad_taste | 17 | 15 | 5 | 2 | 278 | 0.75 | 0.88 | **0.81** | 0.81 |
| bad_smell | 21 | 18 | 6 | 3 | 273 | 0.75 | 0.86 | **0.80** | 0.80 |
| side_effect | 25 | 17 | 4 | 8 | 271 | 0.81 | 0.68 | **0.74** | 0.79 |
| shipping_problem | 29 | 23 | 12 | 6 | 259 | 0.66 | 0.79 | **0.72** | 0.71 |
| poor_durability | 33 | 22 | 7 | 11 | 260 | 0.76 | 0.67 | **0.71** | 0.70 |
| not_effective | 118 | 77 | 29 | 41 | 153 | 0.73 | 0.65 | 0.69 | 0.70 |
| cheap_material | 19 | 15 | 12 | 4 | 269 | 0.56 | 0.79 | 0.65 | 0.65 |
| container_leak | 11 | 6 | 2 | 5 | 287 | 0.75 | 0.55 | 0.63 | 0.70 |
| return_problem | 19 | 10 | 6 | 9 | 275 | 0.62 | 0.53 | 0.57 | 0.57 |
| poor_value_price | 16 | 9 | 7 | 7 | 277 | 0.56 | 0.56 | 0.56 | 0.65 |
| poor_fit | 24 | 19 | 25 | 5 | 251 | 0.43 | 0.79 | 0.56 | 0.56 |
| hard_to_use | 32 | 18 | 18 | 14 | 250 | 0.50 | 0.56 | 0.53 | 0.51 |
| listing_mismatch | 29 | 15 | 24 | 14 | 247 | 0.38 | 0.52 | 0.44 | 0.50 |

\* Only 2 positive test reviews: too few to trust.

**F1 ≥ 0.7** (bold above): Beauty bad_smell, not_effective, shipping_problem; Health bad_taste, bad_smell,
side_effect, shipping_problem, poor_durability. Model counts for these tags are used directly. For the other tags,
counts are adjusted, or only DeepSeek's labels are used.

### Tagging every low-star review (`--score`, `gold/review_tags`)

The final model is retrained on all labeled reviews (Beauty 5,149, Health 5,312) and saved to `models/distill_tags/`.
It tagged **7,986,988** reviews rated 1–2 stars: Beauty 4,069,725 and Health 3,917,263 (246 MB of Parquet).

Share of low-star reviews with each tag, model on all reviews vs DeepSeek on the label sample (2,649 Beauty and
2,812 Health reviews). The label sample takes equal numbers per product tier, so the two columns are not expected
to match exactly.

| Tag | Beauty model | Beauty DeepSeek | Health model | Health DeepSeek |
|---|---|---|---|---|
| not_effective | 0.477 | 0.427 | 0.380 | 0.364 |
| listing_mismatch | 0.161 | 0.156 | 0.116 | 0.103 |
| bad_texture | 0.138 | 0.131 | – | – |
| hard_to_use | 0.123 | 0.113 | 0.115 | 0.116 |
| shipping_problem | 0.115 | 0.096 | 0.104 | 0.093 |
| cheap_material | 0.109 | 0.080 | 0.091 | 0.084 |
| skin_hair_damage | 0.103 | 0.115 | – | – |
| bad_smell | 0.100 | 0.119 | 0.061 | 0.065 |
| poor_durability | 0.076 | 0.103 | 0.111 | 0.125 |
| poor_value_price | 0.061 | 0.050 | 0.043 | 0.047 |
| return_problem | 0.050 | 0.044 | 0.055 | 0.059 |
| container_leak | 0.018 | 0.023 | 0.026 | 0.031 |
| poor_fit | – | – | 0.102 | 0.075 |
| side_effect | – | – | 0.063 | 0.083 |
| bad_taste | – | – | 0.060 | 0.069 |
| inaccurate_reading | – | – | 0.020 | 0.023 |

The ranking is nearly the same: not_effective leads in both categories (about 4 in 10 low-star reviews), and
container_leak is the rarest. Most tags differ by ≤ 0.02. The largest gaps are Beauty not_effective (+0.05),
cheap_material (+0.03) and poor_durability (−0.03), and Health poor_fit (+0.03).

## q23: outliers (`queries/duckdb/q23_outliers.sql`)

**Answers:** EDA, whether extreme prices, bursts of reviews or odd review lengths could distort the results.

**Query:** prices from `gold/product_stats`; reviews per product and day, and review length, from `silver/reviews`.
32.8 s. Reviews over all product-days = `product_stats`: `check_reviews_diff` = 0 in both categories.

| Measure | Beauty | Health |
|---|---|---|
| Products / with a price | 1,028,731 / 380,537 | 797,393 / 331,062 |
| Price median / 99th percentile / max | $15.99 / $199.99 / $12,999.99 | $19.77 / $208.00 / $34,355.69 |
| Products under $1 / $1,000 and up | 310 / 259 | 126 / 415 |
| … of them tiered (≥ 100 reviews) | 16 | 6 |
| Reviews per product-day: 99th percentile / max | 5 / 516 | 7 / 623 |
| Burst days (≥ 50 reviews for one product) / products | 299 / 50 | 920 / 111 |
| Share of all reviews on burst days | 0.1% | 0.2% |
| Low-star share: burst days / other days | 6.4% / 17.2% | 6.2% / 15.5% |
| 5-star share: burst days / other days | 78.7% / 64.7% | 81.6% / 67.6% |
| Verified purchase: burst days / other days | 86.0% / 91.1% | 94.7% / 92.6% |
| Burst products in the good tier | 64% of 50 | 53% of 110 |
| Burst products: median share of their reviews on burst days | 8.2% | 3.8% |
| Empty texts / median length / 99th percentile / max (characters) | 2,215 / 107 / 1,122 / 30,454 | 825 / 105 / 1,159 / 31,088 |

The largest burst: a massage gun in Health with 623 reviews on 2020-08-18 (4,099 in all, 15 of that day's
low-star). The highest prices look like data errors (a $34,356 pack of toilet seat bands with 2 reviews).

## q01: low-star rate per product tier (`queries/duckdb/q01_tier_low_star_rate.sql`)

**Answers:** how much more often bad-tier products get 1–2 star reviews than good-tier ones (background for Q1).

**Query:** low-star rate per category × tier, computed in DuckDB and checked against Spark.

Computed twice: DuckDB from `gold/product_month`, Spark from `silver/reviews`. The difference is 0 in every row.

| Category | Tier | Reviews | Low-star | Low-star rate |
|---|---|---|---|---|
| Beauty | good | 5,142,445 | 404,957 | 7.9% |
| Beauty | mid | 5,696,453 | 877,444 | 15.4% |
| Beauty | bad | 4,694,278 | 1,334,839 | 28.4% |
| Health | good | 6,144,285 | 404,899 | 6.6% |
| Health | mid | 6,890,810 | 941,835 | 13.7% |
| Health | bad | 5,377,576 | 1,416,316 | 26.3% |

## q02: complaints the bad tier has more of (`queries/duckdb/q02_tag_excess_by_tier.sql`)

**Answers:** Q1, which complaints bad-tier products have more of than good-tier products.

**Query:** for each complaint tag, low-star reviews with the tag per 100 reviews, bad tier vs good tier.

Per 100 reviews of any rating: low-star reviews with the tag. Excess = bad − good. Adjusted = excess × precision / recall.
Share = share of the tier's low-star reviews with the tag.

| Category | Tag | Good | Bad | Excess | Adjusted | Share good → bad | F1 |
|---|---|---|---|---|---|---|---|
| Beauty | not_effective | 3.36 | 14.86 | **11.50** | 9.28 | 0.43 → 0.52 | 0.77 |
| Beauty | hard_to_use | 0.81 | 3.79 | 2.98 | 2.30 | 0.10 → 0.13 | 0.54 |
| Beauty | bad_texture | 1.08 | 4.01 | 2.93 | 2.67 | 0.14 → 0.14 | 0.53 |
| Beauty | listing_mismatch | 1.29 | 3.79 | 2.50 | 2.68 | 0.16 → 0.13 | 0.62 |
| Beauty | skin_hair_damage | 0.91 | 3.17 | 2.25 | 1.77 | 0.12 → 0.11 | 0.58 |
| Beauty | poor_durability | 0.56 | 2.60 | 2.04 | 2.48 | 0.07 → 0.09 | 0.63 |
| Beauty | cheap_material | 0.76 | 2.75 | 1.99 | 1.63 | 0.10 → 0.10 | 0.63 |
| Beauty | shipping_problem | 1.04 | 2.87 | 1.83 | 1.71 | 0.13 → 0.10 | 0.75 |
| Beauty | bad_smell | 1.00 | 2.57 | 1.57 | 1.40 | 0.13 → 0.09 | 0.83 |
| Beauty | poor_value_price | 0.45 | 1.66 | 1.21 | 0.96 | 0.06 → 0.06 | 0.47 |
| Beauty | return_problem | 0.37 | 1.53 | 1.16 | 0.84 | 0.05 → 0.05 | 0.52 |
| Beauty | container_leak | 0.13 | 0.51 | 0.38 | 0.68 | 0.02 → 0.02 | 0.29 |
| Health | not_effective | 2.27 | 10.94 | **8.68** | 9.66 | 0.34 → 0.42 | 0.69 |
| Health | poor_durability | 0.63 | 3.42 | 2.79 | 3.17 | 0.10 → 0.13 | 0.71 |
| Health | hard_to_use | 0.73 | 3.02 | 2.29 | 2.04 | 0.11 → 0.12 | 0.53 |
| Health | cheap_material | 0.49 | 2.45 | 1.96 | 1.38 | 0.07 → 0.09 | 0.65 |
| Health | shipping_problem | 0.75 | 2.52 | 1.77 | 1.46 | 0.11 → 0.10 | 0.72 |
| Health | poor_fit | 0.64 | 2.36 | 1.72 | 0.94 | 0.10 → 0.09 | 0.56 |
| Health | listing_mismatch | 0.80 | 2.51 | 1.70 | 1.27 | 0.12 → 0.10 | 0.44 |
| Health | bad_taste | 0.31 | 1.92 | 1.61 | 1.37 | 0.05 → 0.07 | 0.81 |
| Health | bad_smell | 0.34 | 1.70 | 1.35 | 1.19 | 0.05 → 0.06 | 0.80 |
| Health | return_problem | 0.35 | 1.47 | 1.12 | 1.33 | 0.05 → 0.06 | 0.57 |
| Health | side_effect | 0.55 | 1.51 | 0.95 | 1.13 | 0.08 → 0.06 | 0.74 |
| Health | poor_value_price | 0.28 | 1.05 | 0.77 | 0.77 | 0.04 → 0.04 | 0.56 |
| Health | container_leak | 0.18 | 0.66 | 0.48 | 0.66 | 0.03 → 0.03 | 0.63 |
| Health | inaccurate_reading | 0.16 | 0.50 | 0.34 | 0.34 | 0.02 → 0.02 | 1.00 |

Low-star reviews per tier match q01 exactly. One review can have several tags, so the excesses add up to more than
the gap in low-star rate.

## q03: product attributes and low-star rate (`queries/duckdb/q03_attribute_low_star_rate.sql`)

**Answers:** Q2, which product attributes go with a high low-star rate.

**Query:** for each item form, scent and price band, the share of its products in the bad tier.

Products with ≥ 100 reviews (Beauty 38,322, Health 39,082). Bad share = share of the products in the bad tier
(1/3 is normal). Groups with < 50 products dropped. Missing attribute: item form 50–64%, scent 74–89%, price ~25%.

| Category | Attribute | Highest bad share | Lowest bad share |
|---|---|---|---|
| Beauty | item form | clip 0.69 (67), strip 0.61 (76), aerosol 0.52 (163), wax 0.50 (148) | scrunchie 0.15 (123), wand 0.15 (395), oil 0.21 (917) |
| Beauty | price | < $10 0.37 (8,362) | $20–40 0.30 (6,842) |
| Beauty | scent | rose 0.41 (116) | argan oil 0.17 (86), original 0.18 (142) |
| Health | item form | chewable 0.57 (92), gummy 0.48 (588) | softgel 0.23 (639), paste 0.25 (357) |
| Health | price | < $10 0.36 (5,734) | $10–20 0.32 (10,946) |
| Health | scent | aromatherapy 0.65 (55) | original 0.19 (109) |

(n) = products. Missing values ("unknown") have bad share 0.33–0.34.

## q04: products far worse than their subcategory (`queries/duckdb/q04_product_vs_subcategory.sql`)

**Answers:** Q1 at product level, which popular products are much worse than others of the same kind, and why.

**Query:** each product's low-star rate vs its subcategory average; the 10 largest gaps per category (≥ 1,000
reviews, subcategory ≥ 30 products), with the most common complaint in the product's low-star reviews.

| Category | Product | Reviews | Low-star rate | Subcategory | Top complaint (share) |
|---|---|---|---|---|---|
| Beauty | Hair extension tape tabs | 1,074 | 0.757 | Hair Care 0.181 | not_effective (0.90) |
| Beauty | Hismile v34 teeth colour corrector | 2,022 | 0.684 | Hair Care 0.181 | not_effective (0.73) |
| Beauty | 1000 mini rubber bands | 2,842 | 0.669 | Hair Care 0.181 | poor_durability (0.90) |
| Beauty | Roto Clipper electric nail trimmer | 1,218 | 0.677 | Foot, Hand & Nail 0.205 | not_effective (0.83) |
| Beauty | Manscaped nose and ear trimmer | 2,653 | 0.603 | Shave & Hair Removal 0.174 | not_effective (0.93) |
| Beauty | Nair wax strips | 1,186 | 0.580 | Shave & Hair Removal 0.174 | not_effective (0.87) |
| Beauty | CeraVe mineral sunscreen SPF 50 | 1,591 | 0.547 | Skin Care 0.145 | bad_texture (0.79) |
| Beauty | Sleep Styler heatless curler | 1,305 | 0.553 | Hair Care 0.181 | not_effective (0.88) |
| Beauty | Facial cleansing spin brush | 1,012 | 0.514 | Tools & Accessories 0.156 | poor_durability (0.63) |
| Beauty | TOUCHBeauty heated eyelash curler | 1,239 | 0.513 | Tools & Accessories 0.156 | not_effective (0.85) |
| Health | Washing machine lint catchers | 2,160 | 0.806 | Household Supplies 0.169 | not_effective (0.96) |
| Health | Plastic cutlery, 300 count | 1,894 | 0.665 | Household Supplies 0.169 | cheap_material (0.79) |
| Health | Reli. 39 gallon trash bags | 1,132 | 0.645 | Household Supplies 0.169 | listing_mismatch (0.97) |
| Health | Nitrile disposable gloves | 2,964 | 0.627 | Household Supplies 0.169 | cheap_material (0.74) |
| Health | Adjustable focus glasses | 1,116 | 0.592 | Vision 0.159 | not_effective (0.76) |
| Health | Vital Proteins collagen creamer | 1,811 | 0.547 | Vitamins & Supplements 0.131 | bad_taste (0.87) |
| Health | Toothpaste tube squeezer | 1,249 | 0.584 | Medical Supplies 0.174 | not_effective (0.64) |
| Health | DII scrubber dishcloths | 1,325 | 0.573 | Household Supplies 0.169 | cheap_material (0.38) |
| Health | FurZapper pet hair remover | 8,010 | 0.565 | Household Supplies 0.169 | not_effective (1.00) |
| Health | Colgate Optic White overnight whitening | 2,805 | 0.539 | Oral Care 0.167 | not_effective (0.95) |

All 20 are in the top 2% of their subcategory. The window average matches a GROUP BY average for all 111
subcategories. The Hismile teeth product is listed under Hair Care in Amazon's own categories.

## q05: worst brand per subcategory (`queries/duckdb/q05_worst_brand_per_subcategory.sql`)

**Answers:** Q2 for brand, which brand in each subcategory has the highest low-star rate, and what its reviews
complain about.

**Query:** brands with ≥ 3 products and ≥ 1,000 reviews in a subcategory, ranked within subcategories that have
≥ 10 such brands; the worst brand's low-star rate vs the subcategory, and its most common complaint.

| Category | Subcategory (brands) | Worst brand | Products | Reviews | Low-star rate | Subcategory | Times | Top complaint (share) |
|---|---|---|---|---|---|---|---|---|
| Beauty | Skin Care (649) | Mabox | 44 | 2,070 | 0.486 | 0.140 | 3.5 | not_effective (0.84) |
| Beauty | Makeup (303) | City Beauty | 5 | 1,114 | 0.589 | 0.195 | 3.0 | not_effective (0.70) |
| Beauty | Shave & Hair Removal (248) | INVODA | 29 | 1,078 | 0.506 | 0.174 | 2.9 | not_effective (0.75) |
| Beauty | Foot, Hand & Nail Care (454) | Augoog | 65 | 1,337 | 0.576 | 0.199 | 2.9 | not_effective (0.99) |
| Beauty | Tools & Accessories (420) | ZMBeautk | 38 | 1,268 | 0.457 | 0.155 | 2.9 | not_effective (0.87) |
| Beauty | Hair Care (924) | TecUnite | 35 | 2,407 | 0.502 | 0.179 | 2.8 | not_effective (0.73) |
| Beauty | Personal Care (181) | JASON | 34 | 2,071 | 0.492 | 0.189 | 2.6 | not_effective (0.55) |
| Beauty | Fragrance (194) | NovoGlow | 122 | 2,486 | 0.381 | 0.155 | 2.5 | bad_smell (0.77) |
| Beauty | Salon & Spa Equipment (20) | Artist hand | 112 | 1,463 | 0.346 | 0.174 | 2.0 | not_effective (0.44) |
| Beauty | Men's Grooming (26) | Remington | 18 | 3,119 | 0.338 | 0.174 | 1.9 | not_effective (0.66) |
| Beauty | Salon & Spa (34) | Celeb Luxury | 6 | 4,246 | 0.298 | 0.187 | 1.6 | not_effective (0.88) |
| Health | Household Supplies (777) | HESTYA | 12 | 2,508 | 0.790 | 0.166 | 4.8 | not_effective (0.95) |
| Health | Vitamins, Minerals & Supplements (570) | IDEAL PERFORMANCE | 173 | 1,133 | 0.582 | 0.124 | 4.7 | not_effective (0.66) |
| Health | Oral Care (200) | Instant Smile | 32 | 1,441 | 0.581 | 0.163 | 3.6 | poor_fit (0.54) |
| Health | Vision (150) | As Seen On TV | 8 | 1,550 | 0.512 | 0.152 | 3.4 | not_effective (0.72) |
| Health | Health Care (840) | KBAYBO | 41 | 1,254 | 0.534 | 0.162 | 3.3 | poor_durability (0.52) |
| Health | Stationery & Gift Wrapping (69) | WILLBOND | 146 | 1,655 | 0.361 | 0.113 | 3.2 | shipping_problem (0.38) |
| Health | Wellness & Relaxation (131) | Conair | 52 | 1,514 | 0.436 | 0.143 | 3.0 | not_effective (0.75) |
| Health | Mobility & Daily Living Aids (36) | Fanwer | 8 | 2,922 | 0.403 | 0.136 | 3.0 | not_effective (0.74) |
| Health | Medical Supplies & Equipment (415) | 1st Choice | 4 | 1,817 | 0.480 | 0.163 | 2.9 | not_effective (0.61) |
| Health | Diet & Sports Nutrition (198) | Detoxify | 19 | 1,497 | 0.470 | 0.174 | 2.7 | not_effective (0.90) |
| Health | Bathroom Safety, Aids & Accessories (22) | Zhuoyue | 4 | 1,163 | 0.262 | 0.118 | 2.2 | poor_durability (0.56) |
| Health | Mobility Aids & Equipment (18) | DMI | 70 | 6,369 | 0.219 | 0.152 | 1.4 | not_effective (0.29) |

Each brand's low-star count in `product_stats` equals its tagged reviews in `review_tags`.

## q06: early-warning backtest (`queries/duckdb/q06_early_warning_backtest.sql`)

**Answers:** Q3, whether a rise in a product's low-star rate warns early that the product is getting worse.

**Query:** alert when the last 6 months' low-star rate is ≥ threshold above the 6 months before (both ≥ 30 reviews).
Hit = the next 6 months are still ≥ 5 points above the earlier window. Base rate = same outcome without an alert.
Products with ≥ 100 reviews; 4.6M product-months, 77,404 products.

| Category | Threshold | Alerts | Products | Hit rate | Base rate | Lift |
|---|---|---|---|---|---|---|
| Beauty | 5 pts | 34,545 | 13,940 | 0.571 | 0.226 | 2.5 |
| Beauty | 10 pts | 16,903 | 9,715 | 0.703 | 0.278 | 2.5 |
| Beauty | 15 pts | 7,066 | 5,282 | 0.789 | 0.304 | 2.6 |
| Health | 5 pts | 35,525 | 14,485 | 0.569 | 0.221 | 2.6 |
| Health | 10 pts | 16,630 | 9,737 | 0.696 | 0.271 | 2.6 |
| Health | 15 pts | 6,971 | 5,220 | 0.787 | 0.294 | 2.7 |

Window sums checked on 200 random product-months against plain date filters: 200/200 equal.

## q07: keyword search vs DeepSeek labels (`queries/mongo/q07_keyword_share_by_tier.js`)

**Answers:** Q1 the cheap way, whether plain keyword search finds the same complaints as DeepSeek.

**Query:** Atlas Search over the text of the low-star reviews in Atlas (10 most helpful per product × rating);
share of them with the tag's keywords, per tier. DeepSeek = q08 on its own 500 reviews per category × tier.

| Tag | Category | Keywords good / bad | DeepSeek good / bad |
|---|---|---|---|
| bad_smell | Beauty | 0.136 / 0.123 | 0.158 / 0.114 |
| bad_smell | Health | 0.072 / 0.068 | 0.056 / 0.074 |
| container_leak | Beauty | 0.024 / 0.026 | 0.034 / 0.024 |
| container_leak | Health | 0.029 / 0.031 | 0.034 / 0.034 |
| shipping_problem | Beauty | 0.095 / 0.081 | 0.100 / 0.094 |
| shipping_problem | Health | 0.089 / 0.078 | 0.100 / 0.082 |
| skin_hair_damage | Beauty | 0.051 / 0.061 | 0.120 / 0.100 |
| bad_taste | Health | 0.074 / 0.081 | 0.050 / 0.106 |

Keywords: smell, odor, stink, stench · leak, spill · shipping, delivery, package, arrived · rash, burn, itch,
breakout, irritation, allergic, hives · taste, aftertaste, flavor. Denominators: 21,132–32,819 low-star reviews
per cell.

## q08 / q09: ask it twice, DeepSeek tag share per tier (`queries/mongo/q08_tag_share_by_tier.js`, `queries/duckdb/q09_tag_share_by_tier.sql`)

**Answers:** whether the tag shares behind Q1 come out the same from two systems.

**Query:** share of the label sample's low-star reviews (500 per category × tier) with each tag. q08: MQL on Atlas
`review_labels`. q09: DuckDB on the raw label files in GCS.

**Result:** 28 rows (tags + "other") × 3 tiers, **0 differences**.

| Category | Tag | Good | Mid | Bad | Bad − good |
|---|---|---|---|---|---|
| Beauty | not_effective | 0.388 | 0.398 | 0.478 | **+0.090** |
| Beauty | hard_to_use | 0.096 | 0.092 | 0.142 | +0.046 |
| Beauty | cheap_material | 0.054 | 0.062 | 0.086 | +0.032 |
| Beauty | listing_mismatch | 0.174 | 0.162 | 0.116 | −0.058 |
| Beauty | bad_smell | 0.158 | 0.148 | 0.114 | −0.044 |
| Health | bad_taste | 0.050 | 0.068 | 0.106 | **+0.056** |
| Health | not_effective | 0.348 | 0.344 | 0.386 | +0.038 |
| Health | side_effect | 0.096 | 0.090 | 0.068 | −0.028 |

Only the largest gaps shown; all rows are in the query output.

## Tag summaries in Atlas (`mongo/load_tag_summaries.py`)

**Answers:** what the Chat tab can look up about complaints, since it sees only Atlas (`docs/chat_tab_data.md`).

**Query:** DuckDB sums `gold/review_tags` per product, brand and month; loaded into four collections.

| Collection | Documents | Low-star reviews covered |
|---|---|---|
| product_tags (products ≥ 100 reviews) | 77,287 | 67.4% |
| brand_tags (brands ≥ 500 reviews per category) | 12,454 | 78.7% |
| month_category_tags (category × month) | 530 | 100% (7,986,988) |
| tag_info (F1 and how to use each tag) | 26 | – |

Atlas after loading: 311 MB data + 44 MB indexes of the 512 MB free tier.

## Complaint tags on the sampled reviews (`mongo/add_review_tags.py`)

**Answers:** which complaints each low-star review in Atlas makes, so the product page can show the most helpful
reviews with one complaint.

**Query:** the ids of Atlas's 1-2 star reviews joined in DuckDB with `gold/review_tags`; a `tags` list `$set` on each.

| | Reviews |
|---|---|
| 1-2 star reviews in Atlas | 169,798 |
| found in gold/review_tags / updated | 169,798 / 169,798 |
| with no tag (`tags: []`) | 17,548 |
| not_effective / listing_mismatch / hard_to_use | 70,139 / 27,516 / 23,898 |

Tag counts in Atlas = counts in GCS. One product's top 5 reviews with a tag: 0.05 s, `{parent_asin, rating}` index,
20 documents examined. Atlas after: 318 MB data + 47 MB indexes.

## q10: dashboard overview, KPIs per category and month (`queries/duckdb/q10_tab1_category_kpi.sql`)

**Answers:** how big and how bad each of the 10 categories is, and the change vs last month and last year.

**Query:** `category_month` from both data locations; reviews per day (days with data only), low-star rate; self-join
on month − 1 and month − 12. 2,833 rows (category × month); `diff_total` = 0 in every category.

2023-03, the latest reliable month:

| Category | Reviews (all time) | Reviews/day | MoM | YoY | Low-star rate | MoM | YoY |
|---|---|---|---|---|---|---|---|
| Home_and_Kitchen | 66,737,848 | 29,213 | +3.4% | +24.5% | 17.3% | −0.96 pp | −3.31 pp |
| Electronics | 43,408,926 | 13,544 | +1.8% | +15.1% | 20.0% | −0.85 pp | −2.91 pp |
| Health_and_Household | 25,386,056 | 11,791 | +6.3% | +22.0% | 18.5% | −0.92 pp | −1.97 pp |
| Beauty_and_Personal_Care | 23,668,864 | 12,463 | +9.8% | +29.4% | 19.1% | −1.02 pp | −3.81 pp |
| Sports_and_Outdoors | 19,380,047 | 5,684 | +10.4% | +17.4% | 15.9% | −1.25 pp | −3.68 pp |
| Pet_Supplies | 16,673,024 | 7,419 | +7.3% | +21.8% | 19.9% | −1.11 pp | −3.31 pp |
| Toys_and_Games | 16,086,353 | 5,970 | +3.1% | +29.0% | 15.8% | −2.29 pp | −4.90 pp |
| Grocery_and_Gourmet_Food | 14,187,559 | 6,073 | +3.4% | −1.0% | 22.6% | −1.84 pp | −0.60 pp |
| Office_Products | 12,715,095 | 5,021 | +5.3% | +26.5% | 16.9% | −0.92 pp | −3.77 pp |
| Baby_Products | 5,967,958 | 1,957 | +18.6% | +24.8% | 16.0% | −1.58 pp | −3.12 pp |

Why 2023-03: reviews per day vs a year before (median of the 10 categories) are +12% to +23% from 2022-12 to 2023-03,
then −26% (2023-04), −58%, −72%, −81%, −87% (2023-08), −98% (2023-09, to 09-12..14). All 10 fall in the same month,
so the data collection is incomplete from 2023-04, not the business.

## q11: dashboard overview, low-star rate per tier, recent months (`queries/duckdb/q11_tab1_tier_rate_recent.sql`)

**Answers:** how far apart good, mid and bad products are in each category, in the latest reliable month and the 6
months up to it.

**Query:** `product_month` from both data locations (products with ≥ 100 reviews) → category × tier × month → 6-month
RANGE window. 7,875 rows. Reviews in all rows = 157,735,871 = tiered-product reviews (33,945,847 Beauty/Health +
123,790,024 other); the 30 rows for 2023-03 equal a plain GROUP BY (1 month and 6 months: 0 differences).

2022-10 to 2023-03 (6 months), sorted by the bad tier:

| Category | Good | Mid | Bad | Reviews |
|---|---|---|---|---|
| Toys_and_Games | 6.7% | 14.9% | 35.1% | 441,709 |
| Grocery_and_Gourmet_Food | 11.1% | 19.9% | 34.9% | 601,067 |
| Pet_Supplies | 8.8% | 18.2% | 34.6% | 814,127 |
| Electronics | 9.2% | 19.0% | 33.3% | 1,500,251 |
| Office_Products | 7.5% | 15.8% | 33.1% | 379,471 |
| Home_and_Kitchen | 7.1% | 16.6% | 31.8% | 2,756,132 |
| Beauty_and_Personal_Care | 8.9% | 17.9% | 31.7% | 1,176,939 |
| Health_and_Household | 8.4% | 16.8% | 30.7% | 1,280,447 |
| Baby_Products | 7.4% | 16.3% | 29.9% | 176,049 |
| Sports_and_Outdoors | 6.7% | 15.2% | 29.7% | 451,977 |

Every tier is a few points higher than over all years (Beauty bad 31.7% vs 28.4%): recent months have more low-star
reviews in every category (q10: 2023-03 Beauty 19.1% vs 17.2% over all years).

## q12: dashboard overview, products in alert per month (`queries/duckdb/q12_tab1_alerts_by_month.sql`)

**Answers:** in each category and month, what share of products has a low-star rate ≥ 10 points above its 6 months
before (the backtest rule, every month in alert counted).

**Query:** `product_month` from both data locations, two 6-month RANGE windows per product, FILTER count. 2,195 rows,
9.0 s. 2023-03 recomputed with a plain GROUP BY over 2022-10..2023-03 vs 2022-04..2022-09: judged and alert counts
equal in all 10 categories. Products with ≥ 30 reviews in both windows but no review in 2023-03 itself (not judged
that month): 0.2–0.9% per category.

2023-03:

| Category | Products judged | In alert | Share |
|---|---|---|---|
| Grocery_and_Gourmet_Food | 3,932 | 533 | 13.6% |
| Electronics | 8,494 | 957 | 11.3% |
| Office_Products | 2,634 | 284 | 10.8% |
| Toys_and_Games | 2,346 | 247 | 10.5% |
| Home_and_Kitchen | 17,234 | 1,806 | 10.5% |
| Health_and_Household | 7,977 | 791 | 9.9% |
| Beauty_and_Personal_Care | 7,765 | 744 | 9.6% |
| Sports_and_Outdoors | 2,867 | 263 | 9.2% |
| Pet_Supplies | 5,144 | 468 | 9.1% |
| Baby_Products | 1,371 | 113 | 8.2% |

All 10 categories together: 10–12% of judged products in alert through 2021, a peak of 18.1% in 2021-12, back to
10.4% in 2023-03. From 2023-04 the share climbs again (16.5% in 2023-07) while products judged fall from 59,764 to
25,308 (2023-08): the incomplete months, not a real rise.

## q13: dashboard overview, star ratings per category (`queries/duckdb/q13_tab1_star_share.sql`)

**Answers:** in each category and month, what share of reviews has 1, 2, 3, 4 and 5 stars (all products).

**Query:** silver reviews from both data locations, only `rating` and `year_month` read (under 1% of the bytes).
13,504 rows, 19 s. The 5 ratings add up to `category_month.n_reviews` in every category and month (`diff_month` = 0).

2023-03, share of the month's reviews:

| Category | 1★ | 2★ | 3★ | 4★ | 5★ |
|---|---|---|---|---|---|
| Grocery | 17.0% | 5.6% | 7.0% | 8.6% | 61.9% |
| Electronics | 14.6% | 5.4% | 6.6% | 10.6% | 62.7% |
| Pet | 14.0% | 5.9% | 7.6% | 10.4% | 62.0% |
| Beauty | 13.6% | 5.5% | 7.6% | 11.3% | 62.0% |
| Health | 13.4% | 5.0% | 6.7% | 10.7% | 64.1% |
| Home | 11.9% | 5.3% | 7.2% | 10.8% | 64.7% |
| Office | 12.0% | 4.9% | 6.5% | 10.2% | 66.5% |
| Baby | 10.7% | 5.3% | 7.5% | 10.8% | 65.7% |
| Sports | 11.0% | 4.9% | 7.0% | 12.3% | 64.9% |
| Toys | 10.9% | 4.9% | 7.2% | 11.3% | 65.6% |

1★ is 2–3 times 2★ in every category: unhappy customers mostly give the lowest score.

## q14: complaints per month (`queries/duckdb/q14_tab2_complaints_month.sql`)

**Answers:** what low-star reviews complain about in a chosen month or 6 months, and which complaints the bad tier
has more of.

**Query:** low-star reviews with each complaint per category × month × tier (products with < 100 reviews kept as
"untiered"); all reviews per tier for "per 100 reviews". 24,768 rows. Low-star reviews per month = `category_month`
in every month (0 differences); all months added up give q02's excess exactly (Beauty not_effective 11.50).

Share = share of all low-star reviews with the complaint. Excess = per 100 reviews, bad tier − good tier.

| Category | Complaint | Share 2023-03 | Excess 2023-03 | Share 2022-10 to 2023-03 | Excess 2022-10 to 2023-03 | Excess all months |
|---|---|---|---|---|---|---|
| Beauty | not_effective | 0.488 | 12.65 | 0.488 | 12.69 | 11.50 |
| Beauty | listing_mismatch | 0.168 | 2.75 | 0.168 | 2.71 | 2.50 |
| Beauty | bad_texture | 0.136 | 3.12 | 0.134 | 3.09 | 2.93 |
| Beauty | hard_to_use | 0.127 | 3.04 | 0.130 | 3.02 | 2.98 |
| Health | not_effective | 0.397 | 9.65 | | | 8.68 |
| Health | poor_durability | 0.124 | 3.71 | | | 2.79 |

Low-star reviews in 2023-03: Beauty 73,719 (40% from untiered products), Health 67,481 (34%).

## q15: products in alert with the largest rise in low-star reviews (`queries/duckdb/q15_tab2_alert_products.sql`)

**Answers:** which products are getting worse right now, how many customers that hurt, and what their low-star
reviews say.

**Query:** each month, the products in alert (6-month low-star rate ≥ 10 points above the 6 months before, both
≥ 30 reviews), top 10 by the rise in low-star reviews = rise × reviews in the last 6 months (ranking by the rise alone
put products with 44–134 reviews first); their 6-month rate in every month around it; the most common complaint in
the last 6 months. 111,865 rows (product × month). Ranked rows per category × month = min(10, q12 products in
alert) in all 2,195 category-months.

2023-03, top 5:

| Category | Rank | Product | Subcategory | Reviews (6 months) | Before → last 6 months | Rise in low-star reviews | Top complaint (share) |
|---|---|---|---|---|---|---|---|
| Beauty | 1 | OLOV electric body hair trimmer | Shave & Hair Removal | 1,343 | 0.021 → 0.168 | 197 | not_effective (0.63) |
| Beauty | 2 | MINA ibrow henna hair color kit | Hair Care | 409 | 0.327 → 0.513 | 76 | not_effective (0.92) |
| Beauty | 3 | Glaze sheer glow gloss | Hair Care | 455 | 0.380 → 0.521 | 64 | not_effective (0.90) |
| Beauty | 4 | Cetaphil cream to foam face wash | Skin Care | 327 | 0.171 → 0.361 | 62 | shipping_problem (0.64) |
| Beauty | 5 | Remington 1-inch flat iron | Hair Care | 495 | 0.461 → 0.586 | 62 | not_effective (0.87) |
| Health | 1 | ONNIT Alpha Brain nootropic | Vitamins, Minerals & Supplements | 1,377 | 0.112 → 0.283 | 236 | not_effective (0.72) |
| Health | 2 | 4-pack pill organizer | Health Care | 382 | 0.243 → 0.754 | 195 | hard_to_use (1.00) |
| Health | 3 | Conair fabric shaver | Household Supplies | 1,278 | 0.245 → 0.393 | 189 | not_effective (0.79) |
| Health | 4 | SUPRUS electric arc lighter | Household Supplies | 769 | 0.255 → 0.477 | 171 | poor_durability (0.68) |
| Health | 5 | SUPRUS electric candle lighter | Household Supplies | 1,169 | 0.386 → 0.529 | 167 | poor_durability (0.78) |

## q16: low-star rate per subcategory and month (`queries/duckdb/q16_tab2_subcategory_month.sql`)

**Answers:** inside a category, which subcategories have the most low-star reviews and whether they are getting worse.

**Query:** reviews and low-star reviews per subcategory × month, products with ≥ 100 reviews, in the subcategory
groups the tiers use (subcategories with < 30 products, mostly promotion pages, pooled into "Other"). 6–24 groups per
category (Beauty 12, Health 16), 34,760 rows; reviews over the groups = `product_month` in every month (0 differences).

| Category | Subcategory | Reviews 2023-03 | Low-star 2023-03 | Reviews 2022-10 to 2023-03 | Low-star 2022-10 to 2023-03 |
|---|---|---|---|---|---|
| Beauty | Hair Care | 60,945 | 0.196 | 332,428 | 0.192 |
| Beauty | Skin Care | 33,516 | 0.176 | 176,251 | 0.172 |
| Beauty | Makeup | 26,016 | 0.247 | 141,992 | 0.236 |
| Beauty | Fragrance | 9,207 | 0.231 | 49,467 | 0.211 |
| Health | Household Supplies | 63,219 | 0.206 | 360,419 | 0.205 |
| Health | Health Care | 48,775 | 0.205 | 282,011 | 0.196 |
| Health | Diet & Sports Nutrition | 13,000 | 0.224 | 63,284 | 0.233 |
| Health | Wellness & Relaxation | 8,685 | 0.205 | 60,009 | 0.174 |

## q17: brands with the highest low-star rate per window (`queries/duckdb/q17_tab2_brand_window.sql`)

**Answers:** which brands do worst in a category in a chosen month or 6 months, whether they are getting worse,
and what their customers complain about.

**Query:** brands with ≥ 3 products (each ≥ 100 reviews) and ≥ 100 reviews per month in the window (1 month: 100,
6 months: 600); top 10 by low-star rate per category × month × window; change vs the same window 6 months earlier
(only when that window also has enough reviews); complaint counts in the window. 29,688 rows. In 2023-03 about 300
Beauty and 350 Health brands pass the minimum.

| Category | Window ending 2023-03 | Rank | Brand | Products | Reviews | Low-star rate | Change (pts) | Top 3 complaints |
|---|---|---|---|---|---|---|---|---|
| Beauty | 1 month | 1 | Green Hills | 4 | 104 | 0.702 | | not effective 71%, skin/hair damage 32%, listing mismatch 25% |
| Beauty | 1 month | 2 | MANSCAPED | 8 | 239 | 0.490 | −6.9 | not effective 69%, poor durability 37%, hard to use 32% |
| Health | 1 month | 3 | SUPRUS | 7 | 432 | 0.558 | +25.8 | |
| Health | 6 months | 1 | Apex | 19 | 629 | 0.526 | +10.5 | hard to use 82%, not effective 47%, return problem 20% |
| Health | 6 months | 3 | ZALIK | 11 | 737 | 0.486 | +21.2 | hard to use 89%, cheap material 30%, poor durability 20% |
| Health | 6 months | 4 | SUPRUS | 7 | 2,326 | 0.466 | +15.4 | poor durability 73%, not effective 58%, return problem 5% |

## q18: one product month by month (`queries/duckdb/q18_tab3_product_month.sql`)

**Answers:** how one product has done each month, whether it is in alert, and what its low-star reviews complain about.

**Query:** the product's rows of `product_month`, every month from its first review to 2023-09 (0 when no reviews),
6-month windows with ROWS, its complaints from `gold/review_tags`. Inputs: category and product. 6.7 s (Beauty),
8.3 s (Electronics).

B0C6B6KRJC (OLOV body hair trimmer, Beauty's first product in alert in 2023-03):

| Month | Reviews | Low-star | Rate | 6-month rate | 6 months before | In alert | Not effective |
|---|---|---|---|---|---|---|---|
| 2022-09 | 1,110 | 25 | 0.023 | 0.021 | – | no | 14 |
| 2022-12 | 135 | 31 | 0.230 | 0.050 | 0.000 | no | 22 |
| 2023-03 | 112 | 38 | 0.339 | 0.168 | 0.021 | yes | 22 |
| 2023-06 | 16 | 3 | 0.188 | 0.298 | 0.050 | yes | 3 |

All 16 months match q15; the months add up to the product's 3,158 reviews and 304 low-star reviews.

## q19: complaints per subcategory and month (`queries/duckdb/q19_tab3_subcategory_complaints.sql`)

**Answers:** how often each complaint appears in a subcategory, so one product can be compared with it.

**Query:** `gold/review_tags` joined with the subcategory groups; 5,382 rows (12 Beauty and 16 Health groups × month);
low-star reviews equal q16 in every row.

Beauty 2023-03, largest groups:

| Subcategory | Low-star reviews | Not effective | Hard to use | Bad smell |
|---|---|---|---|---|
| Hair Care | 11,925 | 5,956 | 1,534 | 604 |
| Foot, Hand & Nail Care | 6,436 | 4,212 | 911 | 137 |
| Makeup | 6,421 | 3,594 | 570 | 177 |

## q20: one product's most helpful low-star reviews (`queries/mongo/q20_tab3_product_reviews.js`)

**Answers:** what the unhappy customers of one product say, overall and for each complaint.

**Query:** `$match` (product, 1-2 stars) then `$facet`: complaint counts, the 5 most helpful, the 5 most helpful per
complaint (`$topN`). B000BBF4KO (Andis beard trimmer): 0.1 s; not effective 8, poor durability 8, hard to use 5;
most helpful votes 34, 29, 24, 18, 15. Products outside the 10,200 sampled return nothing.

## q21: products the product page can show (`queries/duckdb/q21_tab3_product_list.sql`)

**Answers:** which products can be picked, with their subcategory group, brand and tier.

**Query:** `gold/product_stats` of Beauty and Health, products with a tier, flagged when in the review
sample; with store, attributes and review dates for the page's product card. 77,404 products (Beauty 38,322, Health
39,082) in 30.9 s; equal to `product_month`. In the sample: 5,100
Beauty + 5,100 Health. The page lists the sample plus the 10 products in alert, e.g. 395 in Beauty's Shave & Hair
Removal, 1,071 in Health Care (the largest).

## q22: product attributes on the category page (`queries/duckdb/q22_tab2_attributes.sql`)

**Answers:** Q2 on the dashboard, which attribute values go with more bad-tier products and low-star reviews, in a
window (1 or 6 months up to a month).

**Query:** Beauty and Health products with a tier and a review in the window, per category × subcategory group (and
the whole category) × attribute × value × month (from 2018-01) × window; values with ≥ 30 products. 68,535 rows in
9.0 s. Reviews summed over price band = tiered products' reviews in `product_month`: 276 windows, 0 differences.

A product gets a median of 4 reviews a month (6% get ≥ 30; 32% in 6 months), so tiers stay the ones from all
reviews; the window picks the products and adds up their reviews.

| Beauty item form, 2023-03 | Products | Reviews | Bad share | Low-star share |
|---|---|---|---|---|
| strip (1 month) | 51 | 814 | 64.7% | 23.2% |
| clip (1 month) | 50 | 967 | 62.0% | 19.4% |
| clip (6 months) | 56 | 4,964 | 64.3% | 20.7% |
| strip (6 months) | 64 | 3,775 | 64.1% | 22.7% |

Share of products (2023-03, 1 month) with an item form: 51%. The page offers an attribute where ≥ 10%.

## Chat page: demo questions checked (`app/chat.py`)

**Answers:** whether the Chat page's answers (DeepSeek writing queries, run by the MongoDB MCP server) are right.

**Check:** each answer recomputed with DuckDB from the full data in GCS (`gold/review_tags`, q14, q18). 5-7 s per
question, 1-3 queries each.

| Question | Chat answer (collections) | DuckDB | Same |
|---|---|---|---|
| Health brands with the highest share of low-star reviews about bad taste | Nuzest 97.0% (193 / 199), IQBAR 96.0%, Sprout Living 95.7%, Pure Food 94.9%, OWYN 93.1% (`brand_tags`) | same 5 brands and counts | yes |
| What customers complain about for B000BBF4KO | not effective 65 of 184 (35.3%), poor durability 56, hard to use 25; 2 quotes (`product_tags`, `reviews`) | 65 / 56 / 25 of 184 (q18) | yes |
| Share of shipping complaints in Beauty, 2021-2023 | 11.9% → 12.2% → 12.6% (`month_category_tags`) | 89,496 / 751,260; 94,316 / 774,923; 41,186 / 327,652 (q14) | yes |
| Low-star Health reviews of bad-tier products mentioning a leak | 8 quotes via Atlas Search; no count given, as container leak is "direction only" (`reviews`) | – | – |

Out of scope ("Electronics sales in 2022"): it checked, then said the data has neither Electronics nor sales.

