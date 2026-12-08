# Why Do Customers Give Bad Reviews?

ADSP 32030 Scalable Data Systems, final project.

This project reads 49 million Amazon reviews of beauty and health products and finds **what customers complain
about when they give 1 or 2 stars**, which of those complaints separate bad products from good ones, and whether a
product's decline can be spotted early. A language model labels a sample of reviews, a Spark model copies its
judgement to all 8 million low-star reviews, and the results are served in a Streamlit dashboard with a chat page
that answers new questions from the data.

## The problem

**Who has it.** Brand managers and Amazon sellers of beauty and health products.

**What they do today.** They watch the average star rating. The average tells them *that* something is wrong, not
*what* is wrong, so the same problem (say, a leaking pump) can repeat across hundreds of reviews before anyone
notices.

**What a good answer changes.** A ranked list of the complaints that bad products get *more often than good products
of the same kind*, each marked as fixable by the brand (formula, packaging, listing) or not (shipping, returns,
price), plus an alert when a product starts to get worse. The brand can then decide what to fix first.

## Questions

| # | Question |
|---|---|
| Q1 | Which complaint types show up more in bad products than in good ones, and which of them can the brand fix? |
| Q2 | Which product attributes (item form, material, scent, price band, brand) go with a high low-star rate? |
| Q3 | Can the trend in a product's low-star share warn early that the product is getting worse? |

**Definitions used everywhere.** A *low-star* review has 1 or 2 stars. A product's *low-star rate* is its low-star
reviews divided by all its reviews. Only products with at least 100 reviews are compared (77,404 products, about
two thirds of all reviews). Within each subcategory they are split into thirds by low-star rate: the *good*, *mid*
and *bad* tiers.

## What we found

Bad-tier products get low-star reviews about four times as often as good-tier ones (Beauty 28.4% vs 7.9%, Health
26.3% vs 6.6%). The three questions explain where that gap comes from and how to catch it.

**Q1: the gap is mostly "it doesn't work", which the brand can fix.** Per 100 reviews, bad-tier products get 11.5
more "not effective" complaints than good-tier ones in Beauty and 8.7 more in Health; no other complaint adds more
than 3. The next largest are also product problems (hard to use, poor durability, bad texture), while shipping,
returns and price add under 2 each. Within low-star reviews, good products' complaints lean more to shipping
(Beauty 13% vs 10%) and bad products' to "not effective" (52% vs 43%), so bad products' bad reviews are about the
product itself. Some complaints belong to one kind of product: bad taste in Health's nutrition shakes and bars, bad
smell in fragrances. (`queries/duckdb/q02_*`)

**Q2: bad reviews differ by attribute and brand.** Cheap products (under $10) are slightly more often in the bad tier
(37% and 36% against a normal 33%), and some item forms stand out (clips, strips and aerosols in Beauty; chewables
and gummies in Health). Brands differ too: in 20 of 23 subcategories the worst brand has at least twice the
subcategory's low-star rate, up to 4.8 times. Attribute fields are often empty (scent missing for 74–89% of
products), so these are associations, not causes. (`q03`, `q05`)

**Q3: yes, a rising low-star rate is an early warning.** The rule "low-star rate over the last 6 months is at least
10 points above the 6 months before" flags a product; 70% of flagged products are still clearly worse 6 months
later, against 27–28% of products that were not flagged (2.5 times as likely). The dashboard uses this rule to list
products in alert. (`q06`)

The dashboard shows these results by category, month and product; see [The app](#the-app) below.

## Data

[Amazon Reviews 2023](https://amazon-reviews-2023.github.io/), released by the McAuley Lab (UC San Diego) for
research, downloaded from Hugging Face. The data is not in this repo.

- **Main data**: the categories Beauty_and_Personal_Care and Health_and_Household, reviews and product details,
  27.7 GB of JSON lines; 49,054,920 reviews after cleaning.
- **Comparison data**: 8 more categories (Home and Kitchen, Electronics, and 6 others), 123 GB and 195 million
  reviews, used only on the dashboard's overview page to show how Beauty and Health compare. They have no
  complaint labels.
- **Why it needs scale-out**: one category already runs out of memory on a laptop with 8 GB, so cleaning and
  aggregation run on a Spark cluster.
- **A caveat on dates**: reviews run to September 2023, but from April 2023 on they were not all collected (reviews
  per day fall 26% below the year before in April and 87% in August, in all 10 categories at once), so March 2023 is the latest month treated as
  complete.
- **Outliers are kept**: prices run from $0 to $34,356, and on 1,219 days one product got 50 or more reviews
  (up to 623). Only 22 tiered products have a price under $1 or over $1,000, and the burst days hold 0.1–0.2% of
  all reviews, so neither changes the results. The bursts are mostly praise (6% low-star against 16–17% on other
  days), and the products that have them sit in the good tier more often than a third (`q23`).

## Architecture

![Pipeline](docs/figures/architecture.png)

Each tool does one job, and the data is stored once in Cloud Storage and read in place:

| Stage | Tool | Job | Why this tool |
|---|---|---|---|
| ① Ingest | Cloud Storage | holds the raw files and every Parquet layer | cheap, and both Spark and DuckDB read it directly |
| ② Process | Spark on Dataproc | raw → clean silver → aggregated gold tables; samples | the data does not fit one machine |
| ③ Query | DuckDB | SQL on the gold tables in GCS, for the results and the dashboard | after Spark the tables are small: seconds, no server |
| ④ Documents | MongoDB Atlas | review texts, full-text search, complaint summaries | reviews are documents; Atlas Search finds words in them |
| ⑤ AI step | DeepSeek, then Spark ML | find complaint types and label 10,461 reviews; a model copies the labels to all 8M | an LLM for judgement, a cheap model for scale |
| ⑦ App | Streamlit; MongoDB MCP server | dashboard pages and a chat page | all Python; the MCP server lets an LLM query Atlas |

[`docs/architecture.md`](docs/architecture.md) explains each stage, the alternatives that were not chosen, and how
the LLM labels differ from the model's tags (only the model's tags are used in results).
[`docs/decisions.md`](docs/decisions.md) records the design decisions for each part of the pipeline, with the
reasons and their costs.

### The AI step in short

1. DeepSeek split 2,461 low-star reviews into short complaint phrases; the phrases were clustered and named, which
   gave 12 complaint types for Beauty and 14 for Health (`labeling/taxonomy.md`).
2. DeepSeek labeled 10,461 low-star reviews with those types, quoting the review for each complaint. Code drops a
   quote that is not in the review, and 100 labels were checked by hand: most tags were right, and the few errors
   were borderline cases spread over many types.
3. Labeling all 8 million low-star reviews with the LLM would cost too much, so a TF-IDF + logistic regression model
   in Spark learned the labels and tagged all of them. Against the LLM on held-out reviews, 8 of the 26 complaint
   types reach F1 ≥ 0.7 and are reported as measured; the others are reported as estimates or direction only.

### The app

`streamlit run app/app.py` opens four pages:

- **Overview**: the 10 categories side by side: reviews, low-star rate, tiers, products in alert.
- **Category**: Beauty or Health in one month: what low-star reviews complain about, which subcategories, products
  and brands are getting worse, and which product attributes go with bad-tier products.
- **Product**: one product: what it is (brand, price, attributes), its low-star rate against its subcategory, its
  complaints, and its most helpful low-star reviews by complaint.
- **Chat**: questions in plain English, answered by DeepSeek through the MongoDB MCP server on a read-only database
  user. Every answer lists the queries it ran.

## How the results were checked

- **Ask it twice.** Two key numbers were computed by two systems and match exactly: the low-star rate per tier in
  Spark and in DuckDB (0 differences), and the complaint shares per tier in MQL on Atlas and in SQL on the raw label
  files (28 rows, 0 differences).
- **Every query checks itself.** Each query file states a check, for example that monthly counts add up to the
  totals; `queries/README.md` lists them with the results.
- **The labels.** LLM quotes are verified against the review text, 100 labels were checked by hand, and the Spark
  model is scored against the LLM on reviews it never saw (`spark/distill_tags.py`).
- **The chat page.** Its answers to four demo questions were recomputed with DuckDB from the full data; all match.

## How to run

The pipeline runs in seven steps, in this order. Steps ② and ⑤'s distillation run on Dataproc; everything else
runs on a laptop.

**Setup (once).** Python 3.13, the Google Cloud CLI, and Node.js (only for the chat page).

```bash
pip install -r requirements.txt
gcloud auth login && gcloud auth application-default login   # DuckDB reads GCS with this login, no key file
cp .env.example .env                                           # then fill in the values
set -a; source .env; set +a                                    # makes the values available to the commands below
```

`.env` holds the GCP project, region and bucket, three MongoDB Atlas connection strings (a user that can write, a
read-only one, and one for the chat page), the database name and a DeepSeek API key. It is ignored by git.

**① Ingest**, on a GCP machine (for example the Dataproc master), so the files never touch a laptop:

```bash
bash ingest/hf_to_gcs.sh $GCS_BUCKET Beauty_and_Personal_Care Health_and_Household
```

**② Spark.** Create a small cluster, run the four jobs in order, then delete the cluster:

```bash
gcloud dataproc clusters create amz-cluster --region=$GCP_REGION --image-version=2.2-debian12 \
    --master-machine-type=e2-standard-4 --worker-machine-type=e2-standard-2 --num-workers=2 --max-idle=30m
submit() { gcloud dataproc jobs submit pyspark spark/$1.py --cluster=amz-cluster --region=$GCP_REGION -- --bucket $GCS_BUCKET "${@:2}"; }
submit build_silver --cats Beauty_and_Personal_Care,Health_and_Household
submit build_gold
submit build_review_sample
submit build_label_sample
```

Then copy the two samples to `data/` for the next steps:

```bash
mkdir -p data/review_sample
gcloud storage cat "$GCS_BUCKET/gold/label_sample/part-*" > data/label_sample.jsonl
gcloud storage cat "$GCS_BUCKET/gold/review_sample/products/part-*" > data/review_sample/products.jsonl
gcloud storage cat "$GCS_BUCKET/gold/review_sample/reviews/part-*" > data/review_sample/reviews.jsonl
```

**⑤ AI step**, locally (DeepSeek calls are cached by review id, so a rerun does not pay twice):

```bash
python labeling/extract_phrases.py                       # complaint phrases from the discovery reviews
python labeling/cluster_phrases.py --category beauty     # and --category health; then write labeling/taxonomy.md
python labeling/label_reviews.py --category beauty       # and health: label the sample
python labeling/audit_sample.py                          # 100 labels to check by hand
python labeling/build_label_extra.py                     # extra reviews, training only
python labeling/label_reviews.py --category beauty --extra   # and health
python labeling/compare_classifiers.py --extra           # choose the model settings
gcloud storage cp data/labels_*.jsonl data/label_extra.jsonl data/labels_extra_*.jsonl \
    data/classifier_comparison_extra.json $GCS_BUCKET/raw/deepseek_labels/
submit distill_tags            # test the model on held-out reviews
submit distill_tags --score    # tag every low-star review -> gold/review_tags
```

**④ Atlas**, after the samples and the tags exist:

```bash
python mongo/load_review_sample.py && python mongo/create_indexes.py && python mongo/create_search_index.py
python mongo/load_labels.py && python mongo/load_tag_summaries.py && python mongo/add_review_tags.py
```

**③ ⑥ Queries.** Each query runs on its own and prints its result and time:

```bash
python queries/run_duckdb.py q02     # DuckDB on the Parquet files in GCS
python queries/run_mongo.py q08      # MongoDB Atlas, read-only user
```

**⑦ App:** `streamlit run app/app.py`. The first visit to a page runs its queries (up to two minutes); after
that, clicks are instant.

## Limitations and next steps

- **The complaint tags are a model's copy of an LLM's judgement.** Most complaint types have F1 below 0.7, so their
  sizes are estimates; container leaks in Beauty cannot be measured at all. Better features (sentence embeddings)
  or more LLM labels for rare complaints would help.
- **Associations, not causes.** Q2 compares products that differ in many ways at once, and attribute fields are often
  empty.
- **Only products with ≥ 100 reviews get a tier**, and the tier uses a product's whole history, so a product that
  changed over time sits in one tier.
- **Atlas holds a sample** (the free tier has 512 MB), so review texts are available for 10,200 products.
- **Next**: replay the reviews month by month as a stream to raise alerts as data arrives; tag the 8 comparison
  categories.

## AI usage

- **In the pipeline**: DeepSeek extracts complaint phrases, names clusters and labels reviews; the prompts are in
  `labeling/prompts/`. On the chat page DeepSeek writes the queries; its instructions are in `app/chat_prompt.md`.
  DeepSeek was chosen because it is cheap for 10,000+ calls and has a JSON output mode.
- **For the code**: the code was written with Claude Code, a coding agent, one script at a time and reviewed by the
  author. [`CLAUDE.md`](CLAUDE.md) holds the rules the agent followed.
- **Checks on AI output**: quotes verified by code, labels checked by hand, the model scored against the labels,
  chat answers recomputed with SQL (see above).

## Repository layout

The numbers ①–⑦ are the pipeline stages in the architecture diagram.

```
amazon-bad-reviews/
├── README.md          # this file
├── CLAUDE.md          # rules given to the coding agent
├── .env.example       # names of the settings and secrets the code reads; copy to .env and fill in
├── requirements.txt   # Python packages for everything that runs on a laptop
│
├── ingest/            # ① Hugging Face → GCS
├── spark/             # ② Spark jobs on Dataproc: raw → silver → gold, the samples, ⑤ the distillation model
├── queries/           # ③ ④ ⑥ every query, one per file: q01–q09 answer Q1–Q3, q10–q22 feed the dashboard, q23–q25 profile the data
│   ├── README.md      #    what each query answers, how it was checked, run time
│   ├── duckdb/        #    SQL run with DuckDB on the Parquet files in GCS
│   └── mongo/         #    MQL and Atlas Search pipelines run on MongoDB Atlas
├── mongo/             # ④ load data into Atlas, create indexes and the search index
├── labeling/          # ⑤ find the complaint types, label reviews with DeepSeek, check the labels
│   ├── prompts/       #    the prompts sent to DeepSeek
│   └── taxonomy.md    #    the complaint types and what each one means
├── app/               # ⑦ Streamlit dashboard (overview, category, product) and the chat page
└── docs/
    ├── architecture.md   # the pipeline in detail and why each tool was chosen
    ├── decisions.md      # design decisions by part of the pipeline: why, and at what cost
    ├── chat_tab_data.md  # what the chat page can read
    ├── dashboard_pages.pdf  # screenshots of the four dashboard pages and what each one is for
    └── figures/          # the architecture diagram and Spark screenshots
```
