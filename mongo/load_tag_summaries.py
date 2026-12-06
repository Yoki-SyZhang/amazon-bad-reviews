# ④ + ⑤ Load small summaries of the 8M tagged low-star reviews into Atlas, for the Chat tab.
#
# The Chat tab sees only Atlas, and the tagged reviews (gold/review_tags, 246 MB of Parquet) stay in GCS. These
# summaries let it answer "what do people complain about for this product / brand / month" (docs/chat_tab_data.md).
#   product_tags         one per product. _id = parent_asin. Products with >= 100 reviews (the ones with a tier):
#                        category, subcat, brand, title, tier, n_reviews, n_low, low_star_rate,
#                        tags = {tag: low-star reviews with it}
#   brand_tags           one per category x brand. _id = category|brand. Brands with >= 500 reviews in the category:
#                        n_products, n_reviews, n_low, low_star_rate, tags
#   month_category_tags  one per category x month. _id = category|year_month. All low-star reviews: n_low, tags
#   tag_info             one per category x tag. _id = category|tag. The model's test scores and how far its numbers
#                        can be trusted
# Tags with no reviews are left out of the tags object. Share of a tag = tags.<tag> / n_low.
# DuckDB computes the summaries straight from GCS (your gcloud login); rerunning replaces the four collections.
#
# Reads   gold/review_tags, gold/product_stats, gold/tag_model_metrics; GCS_BUCKET, MONGODB_URI, MONGODB_DB from .env
# Writes  Atlas collections product_tags, brand_tags, month_category_tags, tag_info
import logging
import os
from pathlib import Path

import duckdb
import gcsfs
from dotenv import load_dotenv
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
B = os.environ["GCS_BUCKET"]
MIN_BRAND_REVIEWS = 500
BRAND_KEY = "lower(trim(brand))"                  # "CeraVe" and "Cerave " are one brand
NO_CONCLUSION = {("Beauty_and_Personal_Care", "container_leak"),    # F1 0.29
                 ("Health_and_Household", "inaccurate_reading")}    # only 2 positive test reviews

con = duckdb.connect()
con.register_filesystem(gcsfs.GCSFileSystem(token="google_default"))
logging.getLogger("asyncio").setLevel(logging.CRITICAL)
RT = f"read_parquet('{B}/gold/review_tags/*/*.parquet', hive_partitioning = true)"
PS = f"read_parquet('{B}/gold/product_stats/*.parquet')"
META = {"review_id", "category", "parent_asin", "brand", "tier", "rating", "year_month"}
TAGS = [c for c in con.sql(f"SELECT * FROM {RT} LIMIT 0").columns if c not in META]
SUMS = ", ".join(f"sum({t}) AS {t}" for t in TAGS)   # NULL for the other category's tags

def documents(sql):
    """Run a query; each row becomes a document whose tag columns are folded into one tags object."""
    rel = con.sql(sql)
    out = []
    for row in rel.fetchall():
        d = dict(zip(rel.columns, row))
        tags = {t: int(n) for t in TAGS if (n := d.pop(t, None))}   # pop every tag column, keep counts > 0
        d = {k: (int(v) if k.startswith("n_") else v) for k, v in d.items() if v is not None}
        out.append({**d, "tags": tags})
    return out

products = documents(f"""
    WITH t AS (SELECT category, parent_asin, {SUMS} FROM {RT} GROUP BY category, parent_asin)
    SELECT p.parent_asin AS _id, p.category, p.subcat, p.brand, left(p.title, 150) AS title, p.tier,
           p.n_reviews, p.n_low, round(p.low_star_rate, 4) AS low_star_rate, t.* EXCLUDE (category, parent_asin)
    FROM {PS} p JOIN t ON t.category = p.category AND t.parent_asin = p.parent_asin
    WHERE p.qualified""")
brands = documents(f"""
    WITH b AS (SELECT category, {BRAND_KEY} AS key, mode(brand) AS brand, count(*) AS n_products,
                      sum(n_reviews) AS n_reviews, sum(n_low) AS n_low
               FROM {PS} WHERE {BRAND_KEY} <> '' GROUP BY category, key HAVING sum(n_reviews) >= {MIN_BRAND_REVIEWS}),
         t AS (SELECT category, {BRAND_KEY} AS key, {SUMS} FROM {RT} GROUP BY category, key)
    SELECT b.category || '|' || b.key AS _id, b.category, b.brand, b.n_products, b.n_reviews, b.n_low,
           round(b.n_low / b.n_reviews, 4) AS low_star_rate, t.* EXCLUDE (category, key)
    FROM b JOIN t ON t.category = b.category AND t.key = b.key""")
months = documents(f"""
    SELECT category || '|' || year_month AS _id, category, year_month, count(*) AS n_low, {SUMS}
    FROM {RT} GROUP BY category, year_month""")
def use(category, tag, f1):
    """How far the model's numbers for a tag can be trusted."""
    if (category, tag) in NO_CONCLUSION:
        return "no conclusion"
    return "direct" if f1 >= 0.7 else "adjusted or direction only"

info = [{"_id": f"{c}|{t}", "category": c, "tag": t, "f1": round(f1, 3), "precision": round(p, 3),
         "recall": round(r, 3), "use": use(c, t, f1)}
        for c, t, f1, p, r in con.sql(f"SELECT category, tag, f1, precision, recall "
                                      f"FROM read_json('{B}/gold/tag_model_metrics/*.json')").fetchall()]

db = MongoClient(os.environ["MONGODB_URI"])[os.environ["MONGODB_DB"]]
collections = [("product_tags", products), ("brand_tags", brands), ("month_category_tags", months), ("tag_info", info)]
for name, docs in collections:
    db[name].drop()
    db[name].insert_many(docs, ordered=False)
    print(f"{name:<19} {len(docs):>7,} documents, Atlas count {db[name].count_documents({}):,}")

# Checks: the summaries add up to the source
total = con.sql(f"SELECT count(*) FROM {RT}").fetchall()[0][0]
in_months = sum(d["n_low"] for d in months)
tagged = sum(sum(d["tags"].values()) for d in months)
print(f"month_category_tags n_low {in_months:,} = review_tags rows {total:,}: {in_months == total}")
print(f"tag counts: months {tagged:,}, products {sum(sum(d['tags'].values()) for d in products):,}, "
      f"brands {sum(sum(d['tags'].values()) for d in brands):,}")
print(f"low-star reviews covered: products {sum(d['n_low'] for d in products) / total:.1%}, "
      f"brands {sum(d['n_low'] for d in brands) / total:.1%}")
s = db.command("dbStats")
print(f"database now: data {s['dataSize'] / 2**20:.0f} MB + indexes {s['indexSize'] / 2**20:.0f} MB; M0 limit 512 MB")
