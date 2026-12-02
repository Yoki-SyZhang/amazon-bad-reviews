# Why Do Customers Give Bad Reviews?

ADSP 32030 Scalable Data Systems, final project.
Data: [Amazon Reviews 2023](https://amazon-reviews-2023.github.io/) (McAuley Lab), categories **Beauty_and_Personal_Care** and **Health_and_Household**: 49 million reviews, 27.7 GB of raw JSON.

## The problem

**Who has it.** Brand managers and Amazon sellers in beauty and health products.

**What they do today.** They watch the average star rating. The average tells them *that* something is wrong, not *what* is wrong. The same problem (say, a leaking pump) can repeat across hundreds of reviews before anyone notices it.

**What a good answer changes.** A ranked list of the complaints that bad products get *more often than good products in the same category*, with each complaint marked as fixable by the brand (formula, packaging, listing, price) or not (shipping, third-party sellers). The brand can then decide what to fix first.

## Questions

| # | Question |
|---|---|
| Q1 | Which complaint types show up more in bad products than in good ones, and which of them can the brand fix? |
| Q2 | Which product attributes (item form, scent, price band, brand) go with a high low-star rate? |
| Q3 | Can the trend in a product's low-star share warn early that the product is getting worse? |

**Definitions used everywhere.** A *low-star* review is 1 or 2 stars. A product's *low-star rate* is its low-star reviews divided by all its reviews. Only products with at least 100 reviews are compared. They are split into *good / mid / bad* tiers (thirds by low-star rate) within the same category and subcategory.

## Repository layout

The numbers ①–⑦ are the pipeline stages in the architecture diagram.

```
amazon-bad-reviews/
├── README.md          # this file: problem, data, architecture, how to run, results
├── CLAUDE.md          # instructions given to the Claude coding agent (how it was controlled)
├── .env.example       # names of the settings and secrets the code reads; copy to .env and fill in
├── .gitignore         # keeps .env and data files out of git
│
├── ingest/            # ① Hugging Face → GCS: copy the raw JSONL files into the bucket
├── spark/             # ② Spark jobs on Dataproc: raw → silver → gold Parquet, the samples
│                      #    sent to MongoDB and DeepSeek, the Spark ML classifier, the streaming replay
├── queries/           # every important query, one per file, numbered q01, q02, ...
│   ├── README.md      #    list: what each query answers, how it was checked, run time
│   ├── duckdb/        # ③ SQL run with DuckDB on the gold Parquet
│   └── mongo/         # ④ MQL and Atlas Search pipelines run on MongoDB Atlas
├── mongo/             # ④ load the sample into Atlas, create indexes and the search index
├── labeling/          # ⑤ AI step: find the complaint types, label reviews with DeepSeek, check the labels
│   ├── prompts/       #    the prompts sent to DeepSeek
│   └── taxonomy.md    #    the final list of complaint tags and what each one means
├── analysis/          # ⑥ notebooks that run the queries and answer Q1–Q3 (EDA, ask-it-twice)
├── app/               # ⑦ Streamlit dashboard, plus a Chat tab (DeepSeek + MongoDB MCP server)
│
└── docs/              # everything for reading, not running
    ├── architecture.png  # the pipeline diagram
    ├── numbers.md     #    every key number and the query or job it came from
    ├── figures/       #    charts used in this README and the slides
    └── slides/        #    final presentation
```
