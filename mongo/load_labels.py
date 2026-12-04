# ④ + ⑤ Load the DeepSeek complaint labels into Atlas as review_labels, one document per labeled review.
#
# Each document carries everything a query needs, no join: the label sample and products in Atlas were sampled
# separately, so most labeled products are not in the products collection.
#   _id = review_id; split (discovery / label), category, subcat, tier_group, tier, rating, year_month,
#   helpful_vote, parent_asin, product_title, product_path, title, text      (from the label sample)
#   tags      list of tag names that were found, e.g. ["not_effective", "bad_smell"]   (an array: easy to $unwind)
#   evidence  {tag: quote from the review} for those tags only
# Q1 uses split = "label" only; discovery reviews were used to find the tags (see labeling/taxonomy.md).
# Rerunning replaces the collection.
#
# Reads   data/label_sample.jsonl, data/labels_beauty.jsonl, data/labels_health.jsonl
#         MONGODB_URI, MONGODB_DB from .env (a user that can write)
# Writes  Atlas collection review_labels
import json
import os
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parent.parent
KEEP = ["split", "category", "subcat", "tier_group", "tier", "rating", "year_month", "helpful_vote",
        "parent_asin", "product_title", "product_path", "title", "text"]

def read_jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f]

sample = {r["review_id"]: r for r in read_jsonl(ROOT / "data/label_sample.jsonl")}
labels = read_jsonl(ROOT / "data/labels_beauty.jsonl") + read_jsonl(ROOT / "data/labels_health.jsonl")
assert len({l["review_id"] for l in labels}) == len(labels) == len(sample), "every sampled review labeled once"

docs, local = [], Counter()                       # local = tag counts from the files, to check against Atlas
for l in labels:
    s = sample[l["review_id"]]
    assert (s["category"], s["tier"], s["split"]) == (l["category"], l["tier"], l["split"])
    found = {t: q for t, q in l["tags"].items() if q}   # null = tag not found
    docs.append({"_id": l["review_id"], **{k: s.get(k) for k in KEEP}, "tags": sorted(found), "evidence": found})
    local.update((l["split"], t) for t in found)

load_dotenv(ROOT / ".env")
db = MongoClient(os.environ["MONGODB_URI"])[os.environ["MONGODB_DB"]]
db.review_labels.drop()
db.review_labels.insert_many(docs, ordered=False)
print(f"review_labels: {len(docs):,} documents, Atlas count {db.review_labels.count_documents({}):,}")

# Check: tag counts computed in Atlas = tag counts computed in Python from the local files
atlas = Counter({(d["_id"]["split"], d["_id"]["tag"]): d["n"] for d in db.review_labels.aggregate([
    {"$unwind": "$tags"},
    {"$group": {"_id": {"split": "$split", "tag": "$tags"}, "n": {"$sum": 1}}}])})
print(f"tag counts Atlas = local files: {atlas == local}  ({sum(atlas.values()):,} tags)")

split_counts = Counter((d["split"], d["category"][:6], d["tier"]) for d in docs)
print("reviews per split x category x tier:", dict(sorted(split_counts.items())))
in_products = db.products.count_documents({"_id": {"$in": list({d["parent_asin"] for d in docs})}})
print(f"labeled products also in the products collection: {in_products:,} of {len({d['parent_asin'] for d in docs}):,}")
s = db.command("dbStats")
print(f"database now: data {s['dataSize'] / 1024**2:.0f} MB + indexes {s['indexSize'] / 1024**2:.0f} MB; M0 limit 512 MB")
