# ④ Document store: load the Atlas sample made by spark/build_review_sample.py into MongoDB Atlas.
#
#   products  one document per product (_id = parent_asin), nested fields kept: details, categories
#   reviews   one document per review (_id = review_id), every star rating, the most helpful ones per product
# Atlas M0 is capped at 512 MB (data + indexes); the script prints the size at the end so we can check.
# Rerunning replaces both collections, so the load is repeatable.
#
# Reads   data/review_sample/products.jsonl, data/review_sample/reviews.jsonl
#           (gold/review_sample on GCS, merged into one file per collection, see the README)
#         MONGODB_URI, MONGODB_DB from .env (a user that can write)
# Writes  Atlas collections products, reviews
import json
import os
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parent.parent
DATES = ["ts", "first_review", "last_review"]     # Spark writes timestamps as text; Mongo should store real dates
BATCH = 5000                                      # documents per insert call: fewer round trips to Atlas

load_dotenv(ROOT / ".env")
db = MongoClient(os.environ["MONGODB_URI"])[os.environ["MONGODB_DB"]]
db.command("ping")                                # fail early if the URI, password or IP access list is wrong
print(f"connected to database {db.name}")

def to_doc(line):
    d = json.loads(line)
    for k in DATES:
        if isinstance(d.get(k), str):             # "2021-03-04T05:06:07.000Z" -> datetime
            d[k] = datetime.fromisoformat(d[k].replace("Z", "+00:00"))
    return d

for name in ["products", "reviews"]:
    t0, n = time.time(), 0
    db[name].drop()                               # start clean: a rerun gives the same collection
    batch = []
    with open(ROOT / f"data/review_sample/{name}.jsonl") as f:
        for line in f:                            # read line by line: the file never sits in memory whole
            batch.append(to_doc(line))
            if len(batch) == BATCH:
                db[name].insert_many(batch, ordered=False)
                n, batch = n + len(batch), []
    if batch:
        db[name].insert_many(batch, ordered=False)
        n += len(batch)
    print(f"{name}: {n:,} documents in {time.time() - t0:.0f}s, Atlas count {db[name].estimated_document_count():,}")

s = db.command("dbStats")
mb = lambda x: x / 1024 ** 2
print(f"\ndata {mb(s['dataSize']):.0f} MB, stored (compressed) {mb(s['storageSize']):.0f} MB, "
      f"indexes {mb(s['indexSize']):.0f} MB; M0 limit 512 MB")
