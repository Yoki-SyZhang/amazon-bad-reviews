# Chat tab: what data it can read

## How it gets data

The Chat tab answers questions with DeepSeek, which never touches a database itself. It reads data only through the
**MongoDB MCP server**, which exposes Atlas as tools (`find`, `aggregate`, `count`, `list-collections`,
`collection-schema`, …) and runs them as the read-only user.

```
question → DeepSeek picks a tool and writes the query → MCP server runs it on Atlas → result → DeepSeek → answer
```

So **everything the Chat tab knows is what is stored in Atlas**. The full data (49M reviews, the 8M tagged low-star
reviews) stays in GCS as Parquet, which the MCP server cannot see; Atlas holds a sample plus small summaries.

## What is in Atlas (database `amazon_reviews`)

Beauty_and_Personal_Care and Health_and_Household, reviews up to 2023-09.

| Collection | One document = | Count | Use it for |
|---|---|---|---|
| `products` | a sampled product: title, brand, price band, tier, low-star rate, `details`, `categories` | 10,200 | product facts |
| `reviews` | a review of those products (10 most helpful per star rating); full-text search on `title`, `text`; 1-2 star reviews have `tags` = the complaints the model found (`[]` = none) | 458,464 | finding and quoting real reviews, e.g. low-star reviews with one complaint |
| `review_labels` | a low-star review with DeepSeek's `tags` and a quote per tag (`evidence`) | 5,461 | **not readable by the Chat tab**: kept for the ask-it-twice check (q08) |
| `product_tags` | a product with ≥ 100 reviews: subcat, brand, tier, low-star rate, `tags` = {tag: low-star reviews with it} | 77,287 | a product's complaints, worst products |
| `brand_tags` | a brand with ≥ 500 reviews in a category: products, reviews, low-star rate, `tags` | 12,454 | a brand's complaints, brand vs brand |
| `month_category_tags` | a category × month (2001-01 to 2023-09): low-star reviews, `tags` | 530 | how complaints change over time |
| `tag_info` | a category × tag: model F1, precision, recall, `use` | 26 | how far a tag's numbers can be trusted |

A tag is a complaint type (not_effective, bad_smell, …; see `labeling/taxonomy.md`). The last four are summaries of
all 7,986,988 low-star reviews, tagged by the Spark model (`mongo/load_tag_summaries.py`). Share of a tag =
`tags.<tag> / n_low`. Every complaint number the Chat tab gives comes from these four, so all answers use the same
source; the Chat tab's database user is not allowed to read `review_labels` (DeepSeek's 5,461 labels).

## Rules for reading it

- `reviews` is a sample (low-star reviews are over-represented), so its counts are not totals or real rates.
- `tag_info.use`: `direct` (F1 ≥ 0.7) can be quoted; `adjusted or direction only` gives a direction;
  `no conclusion` (Beauty container_leak, Health inaccurate_reading) should not be used.
- Not in Atlas: products with < 100 reviews (`product_tags` covers 67% of low-star reviews, `brand_tags` 79%),
  total reviews per month (`month_category_tags` has low-star only), other categories, price history, sales.
  The answer should say the data does not have it.
