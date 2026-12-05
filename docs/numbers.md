# Key numbers

Results worth quoting in the README and slides, one section per pipeline step. Each number says which script or
output it comes from.

## ⑤ 6.4 Distillation: how well the Spark model copies DeepSeek's tags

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
