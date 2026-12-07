# CLAUDE.md

Rules for Claude Code when working in this repo.

## The project

"Why do customers give bad reviews?" An analysis of Amazon Reviews 2023 (Beauty_and_Personal_Care and
Health_and_Household, plus 8 categories for comparison) for brand managers. The pipeline is: Hugging Face → Cloud
Storage → Spark on Dataproc → Parquet queried by DuckDB → MongoDB Atlas, with DeepSeek labeling a sample and Spark ML
tagging all low-star reviews. The results are shown in a Streamlit dashboard with a Chat page (DeepSeek and the
MongoDB MCP server). The questions, findings and run steps are in `README.md`.

## Read first

- `README.md`: the problem, the questions (Q1–Q3), the findings and how to run each stage ①–⑦.
- `docs/architecture.md`: how data moves between the tools, and why each tool was chosen.
- `docs/decisions.md`: the design decisions, recorded by part of the pipeline, each with why, its cost and where
  it shows in the repo. Read it before proposing a different approach. When the user decides something, update the
  matching entry, or add one in the right section.
- `queries/README.md`: every query, what it answers, how it is checked and how long it takes.
- `docs/numbers.md` (and `docs/numbers_other_categories.md`): the key numbers of each step.

## How to work with the user

- The user is learning by rebuilding the project and wants to understand every file in it.
- Write one complete script at a time, under about 100 lines. Before running it, explain what it does and why.
  Long jobs (Dataproc, DeepSeek batches) run while the user reads the code and asks questions. Don't write several
  scripts at once.
- Explain in Chinese, slowly, one step at a time; unpack one-liners and library calls. Write code, repo files and
  commit messages in English.
- Follow the pipeline order ①–⑦. Build one dashboard page at a time, and only after the user has agreed on its
  design.
- Give commands ready to copy and paste.
- Commit only when the user asks. Never push unless asked.

## Code and results

- Every query file starts with a header: what it answers, the techniques, how the result is checked, and the
  runtime. A new query is checked against the source (two ways when possible), and its key numbers go into
  `docs/numbers.md` (each section starts with **Answers:** and **Query:**). Each Spark job checks its own totals.
- Numbers in the README, slides and dashboard come from script or query output, never typed from memory.
- Queries are stored once, in `queries/`. The command line and the dashboard run them through the same runner.
- Definitions used everywhere:
  - low-star review = 1 or 2 stars;
  - tiers rank products with ≥ 100 reviews within their subcategory group (good / mid / bad thirds);
  - 2023-03 is the latest complete month, because reviews from 2023-04 on were not all collected;
  - results use the Spark model's tags, and DeepSeek's labels only train and check the model;
  - complaints with F1 < 0.7 are reported as an estimate or a direction, and Beauty container_leak and Health
    inaccurate_reading are not reported.

## Writing repo files

- A reader who has only this repo must be able to follow every file. Don't refer to anything outside it; say
  what the thing is in words.
- Be concise without cutting what a newcomer needs. Go from general to specific, and connect points instead of
  listing them.
- Write the current state. Don't leave change history such as "changed on…" or "originally…".

## Security and cost

- Secrets live only in `.env`, which `.gitignore` excludes. Never print them, or put them in code, docs, slides or
  recordings. `.env.example` lists the variables (`GCP_PROJECT`, `GCP_REGION`, `GCS_BUCKET`, `MONGODB_URI`,
  `MONGODB_URI_READONLY`, `MONGODB_URI_CHAT`, `MONGODB_DB`, `DEEPSEEK_API_KEY`) with placeholders only.
- Don't hardcode the bucket or project id; read them from `.env`. GCS is read with the user's own `gcloud` login,
  with no storage keys. Don't create keys or grant extra roles to service accounts.
- Atlas has three users: one that writes (loading scripts), one that only reads (queries and dashboard), and one
  for Chat that cannot read the LLM labels. The Chat page runs the MCP server read-only with five read tools.
- Stay on the free tier: never upgrade to a billing account. Delete each Dataproc cluster when its run ends.
- Before every commit, scan the changes for connection strings, API keys, and the bucket and project names.
