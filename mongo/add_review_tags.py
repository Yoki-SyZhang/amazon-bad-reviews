# ④ + ⑤ Add each sampled low-star review's complaint tags to Atlas, so the product page can pick reviews by complaint.
#
# Atlas `reviews` has the review text but not the complaints; gold/review_tags (GCS) has the complaints but not the
# text. This writes one new field on every 1-2 star review in Atlas:
#   tags   list of the complaints the model found, e.g. ["not_effective", "bad_smell"]; [] = none of them
# Then one query finds "the most helpful low-star reviews of this product that complain it does not work":
#   find({parent_asin: ..., rating: {$lte: 2}, tags: "not_effective"}).sort({helpful_vote: -1}).limit(5)
# 3-5 star reviews get no field. Every tag is written, also the two the dashboard does not show (the page leaves
# those out). Rerunning sets the same lists again, so the result does not change.
#
# Reads   Atlas collection reviews; gold/review_tags; GCS_BUCKET, MONGODB_URI, MONGODB_DB from .env
# Writes  field tags on the 1-2 star documents of Atlas collection reviews
import logging
import os
from collections import Counter
from pathlib import Path

import duckdb
import gcsfs
import pandas as pd
from dotenv import load_dotenv
from pymongo import MongoClient, UpdateOne

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
B = os.environ["GCS_BUCKET"]
LOW = {"rating": {"$lte": 2}}                     # 1-2 stars = a bad review
BATCH = 5_000                                     # updates sent to Atlas in one request

db = MongoClient(os.environ["MONGODB_URI"])[os.environ["MONGODB_DB"]]
ids = pd.DataFrame({"review_id": [d["_id"] for d in db.reviews.find(LOW, {"_id": 1})]})
print(f"1-2 star reviews in Atlas: {len(ids):,}")

# DuckDB: join those ids with the tagged reviews in GCS (only the matching rows come back)
con = duckdb.connect()
con.register_filesystem(gcsfs.GCSFileSystem(token="google_default"))
logging.getLogger("asyncio").setLevel(logging.CRITICAL)
con.register("ids", ids)
rows = con.sql(f"""
    SELECT t.* EXCLUDE (parent_asin, brand, tier, rating, year_month, category)
    FROM read_parquet('{B}/gold/review_tags/*/*.parquet', hive_partitioning = true) t
    JOIN ids USING (review_id)""").df()
TAGS = [c for c in rows.columns if c != "review_id"]
rows[TAGS] = rows[TAGS].fillna(0)                 # the other category's tags are NULL: count them as "no"
print(f"found in gold/review_tags: {len(rows):,}")

# One column per tag (1 / 0) -> one list per review
tag_lists = {r.review_id: [t for t in TAGS if getattr(r, t) == 1] for r in rows.itertuples(index=False)}
updates = [UpdateOne({"_id": rid}, {"$set": {"tags": tags}}) for rid, tags in tag_lists.items()]
for i in range(0, len(updates), BATCH):
    db.reviews.bulk_write(updates[i:i + BATCH], ordered=False)
print(f"updated: {len(updates):,} documents")

# Checks: every low-star review got the field, and the tag counts in Atlas equal the counts in GCS
missing = db.reviews.count_documents({**LOW, "tags": {"$exists": False}})
print(f"1-2 star reviews without tags: {missing:,} (should be 0)")
gcs = Counter(t for tags in tag_lists.values() for t in tags)
atlas = {d["_id"]: d["n"] for d in db.reviews.aggregate([{"$match": LOW}, {"$unwind": "$tags"},
                                                        {"$group": {"_id": "$tags", "n": {"$sum": 1}}}])}
print(f"tag counts equal (GCS vs Atlas): {dict(gcs) == atlas}")
print(f"reviews with no tag: {sum(not t for t in tag_lists.values()):,}")
print("most common tags:", ", ".join(f"{t} {n:,}" for t, n in gcs.most_common(5)))
s = db.command("dbStats")
print(f"database now: data {s['dataSize'] / 2**20:.0f} MB + indexes {s['indexSize'] / 2**20:.0f} MB; M0 limit 512 MB")
