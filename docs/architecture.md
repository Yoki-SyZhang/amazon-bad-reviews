# Architecture

How the data moves from the public files to the dashboard, what each tool does, and why it was chosen. The numbers
①–⑦ are the folders of the repo (see the README's repository layout). Every number quoted here comes from a
script's or query's own output.

## The pipeline

Colors: blue = Cloud Storage, orange = Spark on Dataproc, purple = LLM, yellow = DuckDB, green = MongoDB Atlas,
gray = the source data and what people see. A picture of the same diagram for slides: `docs/figures/architecture.png`.

```mermaid
flowchart LR
    HF["Amazon Reviews 2023<br/>Hugging Face, JSON lines<br/>27.7 GB + 123 GB"]
    RAW[("GCS raw/<br/>JSON lines")]
    SILVERJOB["Spark: build_silver<br/>clean, dedupe"]
    SILVER[("GCS silver/<br/>Parquet, 49M reviews")]
    GOLDJOB["Spark: build_gold<br/>aggregate, rank tiers"]
    GOLD[("GCS gold/<br/>Parquet tables")]
    SAMPLE["Spark: draw samples"]
    LLM["⑤ DeepSeek API<br/>find complaint types,<br/>LLM labels on 10,461 reviews"]
    ML["⑤ Spark ML<br/>TF-IDF + logistic regression<br/>model tags on all 8M<br/>low-star reviews"]
    DUCK["③ DuckDB<br/>SQL on gold in GCS"]
    ATLAS[("④ MongoDB Atlas<br/>review sample,<br/>complaint summaries")]
    ANALYSIS["⑥ Analysis<br/>Q1–Q3, ask it twice"]
    APP["⑦ Streamlit dashboard<br/>Overview, Category, Product"]
    CHAT["⑦ Chat page<br/>DeepSeek + MongoDB MCP server"]

    HF -->|"① ingest"| RAW
    RAW -->|"②"| SILVERJOB --> SILVER -->|"②"| GOLDJOB --> GOLD
    SILVER -->|"②"| SAMPLE
    SAMPLE -->|"⑤ label sample"| LLM
    LLM -->|"⑤ LLM labels = training data"| ML
    SILVER --> ML
    ML -->|"⑤ model tags (review_tags)"| GOLD
    SAMPLE -->|"④ review sample"| ATLAS
    LLM -->|"④ LLM labels (5,461), ask it twice only"| ATLAS
    GOLD -->|"④ model tags: summaries +<br/>tags on sampled reviews"| ATLAS
    GOLD --> DUCK
    DUCK --> ANALYSIS
    ATLAS --> ANALYSIS
    DUCK --> APP
    ATLAS --> APP
    ATLAS -->|"read-only"| CHAT

    classDef gcs fill:#dbeafe,stroke:#2563eb
    classDef spark fill:#ffedd5,stroke:#ea580c
    classDef ai fill:#ede9fe,stroke:#7c3aed
    classDef mongo fill:#dcfce7,stroke:#16a34a
    classDef duck fill:#fef9c3,stroke:#ca8a04
    classDef app fill:#f3f4f6,stroke:#4b5563
    class RAW,SILVER,GOLD gcs
    class SILVERJOB,GOLDJOB,SAMPLE,ML spark
    class LLM ai
    class ATLAS mongo
    class DUCK duck
    class HF,ANALYSIS,APP,CHAT app
```

| Stage | Tool | In → out | Code | Scale |
|---|---|---|---|---|
| ① Ingest | `curl` + `gcloud storage` on a GCP machine | Hugging Face files → `raw/` | `ingest/` | 27.7 GB (Beauty, Health) + 123 GB (8 comparison categories) |
| ② Process | Spark on Dataproc | `raw/` → `silver/` → `gold/`; samples for Atlas and the LLM | `spark/build_*.py` | 49.1M reviews (+ 195M in the comparison categories) |
| ③ Query | DuckDB | `gold/` and `silver/` Parquet in GCS → tables for the slides and the dashboard | `queries/duckdb/` | 1–45 s per query from a laptop |
| ④ Documents | MongoDB Atlas (free M0) | review sample, labels, complaint summaries | `mongo/`, `queries/mongo/` | 458k reviews of 10,200 products; 365 MB of 512 MB |
| ⑤ AI step | DeepSeek API, then Spark ML | sampled low-star reviews → complaint labels → a model that tags all of them | `labeling/`, `spark/distill_tags.py` | 10,461 labeled; 7,986,988 tagged |
| ⑥ Analysis | DuckDB + MQL | queries q01–q09 → answers to Q1–Q3; q23–q25 → data profile | `queries/` | |
| ⑦ App | Streamlit + Altair; DeepSeek + MongoDB MCP server | queries q10–q22 → 4 pages | `app/` | |

## Each stage, and why this tool

### ① Ingest: files straight into Cloud Storage

The dataset is published as JSON lines on Hugging Face, one reviews file and one product file per category.
`ingest/hf_to_gcs.sh` streams each file into the bucket (`curl | gcloud storage cp -`), run on a Dataproc master
node, so nothing is written to a laptop disk and the copy uses Google's network (17–43 MB/s per file). Sizes are
checked against Hugging Face after each copy.

- **Why GCS**: cheap storage that both Spark (Dataproc) and DuckDB read directly, so the data is stored once and
  every later step reads it in place.
- **Not chosen**: downloading to the laptop (about 100 GB free disk, home network) or to a VM disk (one more copy).

### ② Process: Spark on Dataproc, raw → silver → gold

Three layers, each split by category: raw holds the JSON files, silver and gold hold Parquet. The 8 comparison
categories have the same layers under `other_categories/`.

| Layer | What it holds | Beauty + Health | 8 comparison categories |
|---|---|---|---|
| raw | the JSON files as published | 27.7 GB | 123.2 GB, deleted once the gold checks passed |
| silver | cleaned facts: one row per review (49,054,920 after removing rows without rating or product and duplicates) and per product; a `review_id` key | 10.3 GB | 44.0 GB |
| gold | tables that answer the questions: per product (low-star rate, attributes, tier), per product × month, per category × month, tier cuts, the samples, and the complaint tags | 0.8 GB | 1.3 GB (no complaint tags) |

`build_silver.py` cleans, `build_gold.py` aggregates and ranks the tiers (products with ≥ 100 reviews, ranked by
low-star rate within their subcategory, cut in thirds), `build_review_sample.py` and `build_label_sample.py` draw the
samples for Atlas and the LLM with a fixed hash order, so every rerun gives the same rows. Each job checks its own
totals (for example, reviews summed over products = silver reviews: 49,054,920 = 49,054,920).

- **Why Spark**: the data does not fit one machine. Reading one category on a laptop with 8 GB of memory ran out
  of memory; the comparison categories add 195M reviews. Spark splits the files across workers and spills to disk.
- **Why Dataproc**: managed Spark on the same cloud as the bucket, so it reads GCS without copying. The cluster is
  created for a run and deleted right after (free account: at most 8 vCPUs, e.g. one e2-standard-4 master + two
  e2-standard-2 workers).
- **Why Parquet**: columnar and compressed. A query reads only the columns it needs: the star-rating query (q13)
  reads under 1% of the silver bytes.

### ③ Query: DuckDB on the Parquet files in GCS

Every analysis and dashboard table that needs the full data is one SQL file in `queries/duckdb/`. DuckDB runs on the
laptop and reads the Parquet files in the bucket over the network with the user's own Google login (no storage key
in the repo or `.env`).

- **Why DuckDB**: after Spark has reduced 27.7 GB to gold tables of 0.8 GB, the questions are SQL over
  small tables, where a cluster only adds start-up time. DuckDB needs no server, has the SQL the questions need
  (window functions over date ranges, `QUALIFY`, `UNPIVOT`, `GROUPING SETS`, `COLUMNS(*)`), and answers in
  1–45 s. The dashboard imports the same runner, so a chart shows exactly what `python queries/run_duckdb.py qNN`
  prints.
- **Not chosen**: BigQuery (loading the data into a second system for the same queries); Spark for these queries
  (minutes of cluster start-up for each question).

### ④ Documents: MongoDB Atlas

Atlas holds review texts, the model's complaint tags (on the sampled reviews and summed up), and the LLM labels for
one check. The 8M model tags themselves stay in GCS.

| Collection | Documents | Used by |
|---|---|---|
| products, reviews | 10,200 sampled products; the 10 most helpful reviews per star rating of each (458,464) | Product page review cards, Chat, keyword search |
| reviews.tags | model tags on the 169,798 sampled low-star reviews | Product page, Chat |
| review_labels | 5,461 LLM labels with quotes | ask it twice only |
| product_tags, brand_tags, month_category_tags, tag_info | model tags summed per product, brand, month; model scores | Chat |

- **Why Atlas**: review text is a document, not a row; Atlas Search gives full-text search with an English analyzer
  (`leaking` finds `leak`) and filters (category, tier, rating) in one step; compound indexes make one product's
  reviews a lookup of 20 documents instead of a scan. It is also what the MongoDB MCP server connects to.
- **Why a sample**: the free M0 tier holds 512 MB (data + indexes), so the full data stays in GCS and Atlas gets a
  sample chosen to answer the product-level questions. After loading: about 365 MB.

### ⑤ AI step: an LLM labels a sample, Spark ML copies it to all reviews

1. **Find the complaint types**: DeepSeek splits 2,461 low-star reviews into short complaint phrases; the phrases are
   turned into vectors (a small local sentence model), clustered with KMeans per category, and each cluster is
   named. The result is 12 complaint types for Beauty and 14 for Health (`labeling/taxonomy.md`).
2. **Label**: DeepSeek answers every type for every review of the label sample, with a quote from the review as
   evidence; code drops a quote that is not in the review. 10,461 reviews labeled; 100 checked by hand.
3. **Distill**: labeling all 8M low-star reviews with the LLM would cost too much and take days, so a cheap model
   learns the labels: TF-IDF of words + one logistic regression per complaint, in Spark ML on Dataproc. Settings
   were chosen locally by cross-validation; on 300 test reviews per category, F1 against the LLM is ≥ 0.7 for 8 of
   26 complaints, and the dashboard says how far each complaint's numbers can be trusted.

**Two kinds of labels.** Only the model tags are used for results, so every number counts complaints the same way,
over all reviews.

| | Made by | Reviews | Used for |
|---|---|---|---|
| LLM labels | DeepSeek | 10,461 | training and testing the model; ask it twice (q08, q09) |
| Model tags | Spark ML | 7,986,988 | all complaint numbers: Q1, dashboard, Chat |

- **Why DeepSeek**: a low price per token and a reliable JSON output mode, which matters for 10,000+ calls.
- **Why distillation in Spark**: 7,986,988 reviews are tagged in one job next to the data; the LLM is used only
  where its judgement is needed.

### ⑥ Analysis

The three questions are answered by queries q01–q09 (DuckDB and MQL), and two key numbers are computed two ways to
show the pipeline is consistent: low-star rate per tier in Spark and DuckDB, and complaint shares in MQL and SQL
(28 rows, 0 differences). See `queries/README.md`.

### ⑦ App: Streamlit dashboard and Chat

- **Dashboard**: three pages (Overview, Category, Product) in Streamlit with Altair charts. Each page runs the
  query files at first use and caches the results, so clicks only filter tables in memory.
- **Chat**: DeepSeek reads the question and decides which query to run; the MongoDB MCP server runs it on Atlas;
  the page passes messages between the two until DeepSeek answers, and lists every query it ran.
- **Why Streamlit**: the whole app is Python, the same language as the queries, and runs with one command.
- **Why an MCP server**: it turns Atlas into tools any LLM can call, so the Chat page needs no query code of its own.

## Security and cost

- Secrets (DeepSeek key, Atlas connection strings) live only in `.env`, which git ignores. GCS is read with the
  user's own Google login; there is no storage key.
- Atlas has three database users: one that can write (loading scripts), one read-only (dashboard and queries), and
  one for Chat that can read the products, reviews and summaries but not the LLM labels.
- The Chat page's MCP server runs locally in read-only mode, and only five read tools are given to the LLM.
- Dataproc clusters are deleted after each run; the project stays on the free tier (no billing upgrade).
